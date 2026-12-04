from unittest import mock, skipUnless

from django.db import DatabaseError, IntegrityError, connection, transaction
from django.test import TestCase, TransactionTestCase
from django.test.utils import CaptureQueriesContext

from accounts.roles import STAFF
from core.testing import make_product, make_user
from inventory.models import MAX_MOVEMENT_QUANTITY, MovementType, Product, StockMovement
from inventory.services import StockError, record_movement


class RecordMovementTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = make_user("clerk", role=STAFF)

    def setUp(self):
        self.product = make_product(quantity=10)

    def record(self, movement_type, quantity, product=None):
        return record_movement(
            product=product or self.product,
            movement_type=movement_type,
            quantity=quantity,
            user=self.user,
            reference="TEST",
        )

    def assertStock(self, expected):
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity_on_hand, expected)

    # --- stock in / stock out -------------------------------------------------------

    def test_stock_in_adds_quantity_and_records_who(self):
        movement = self.record(MovementType.STOCK_IN, 5)

        self.assertStock(15)
        self.assertEqual(movement.quantity, 5)
        self.assertEqual(movement.balance_after, 15)
        self.assertEqual(movement.recorded_by, self.user)
        self.assertIsNotNone(movement.created_at)

    def test_stock_out_subtracts_quantity(self):
        movement = self.record(MovementType.STOCK_OUT, 4)

        self.assertStock(6)
        self.assertEqual(movement.quantity, -4)
        self.assertEqual(movement.balance_after, 6)

    def test_stock_out_of_entire_balance_is_allowed(self):
        self.record(MovementType.STOCK_OUT, 10)
        self.assertStock(0)

    def test_stock_out_cannot_make_quantity_negative(self):
        with self.assertRaises(StockError) as raised:
            self.record(MovementType.STOCK_OUT, 11)

        self.assertIn("Not enough stock", raised.exception.message_dict["quantity"][0])
        self.assertStock(10)
        self.assertFalse(StockMovement.objects.exists())

    def test_quantity_must_be_positive_for_in_and_out(self):
        for movement_type in (MovementType.STOCK_IN, MovementType.STOCK_OUT):
            for quantity in (0, -3):
                with self.subTest(movement_type=movement_type, quantity=quantity):
                    with self.assertRaises(StockError) as raised:
                        self.record(movement_type, quantity)
                    self.assertIn("greater than zero", raised.exception.message_dict["quantity"][0])
        self.assertStock(10)

    def test_quantity_must_be_a_whole_number(self):
        with self.assertRaises(StockError):
            self.record(MovementType.STOCK_IN, 2.5)

    def test_quantity_is_capped(self):
        for movement_type in (MovementType.STOCK_IN, MovementType.STOCK_OUT, MovementType.ADJUSTMENT):
            for quantity in (MAX_MOVEMENT_QUANTITY + 1, 2**62):
                with self.subTest(movement_type=movement_type, quantity=quantity):
                    with self.assertRaises(StockError) as raised:
                        self.record(movement_type, quantity)
                    self.assertIn("cannot be more than 1,000,000", raised.exception.message_dict["quantity"][0])
        self.assertStock(10)

        self.record(MovementType.STOCK_IN, MAX_MOVEMENT_QUANTITY)  # the cap itself is allowed
        self.assertStock(10 + MAX_MOVEMENT_QUANTITY)

    def test_inactive_product_is_rejected(self):
        self.product.is_active = False
        self.product.save()

        with self.assertRaises(StockError) as raised:
            self.record(MovementType.STOCK_IN, 1)
        self.assertIn("product", raised.exception.message_dict)

    def test_unknown_movement_type_is_rejected(self):
        with self.assertRaises(StockError):
            self.record("GIFT", 1)

    # --- adjustments ------------------------------------------------------------------

    def test_adjustment_down_records_the_difference(self):
        movement = self.record(MovementType.ADJUSTMENT, 7)

        self.assertStock(7)
        self.assertEqual(movement.quantity, -3)
        self.assertEqual(movement.balance_after, 7)

    def test_adjustment_up_records_the_difference(self):
        movement = self.record(MovementType.ADJUSTMENT, 12)

        self.assertStock(12)
        self.assertEqual(movement.quantity, 2)

    def test_adjustment_to_zero_is_allowed(self):
        self.record(MovementType.ADJUSTMENT, 0)
        self.assertStock(0)

    def test_adjustment_matching_current_stock_is_rejected(self):
        with self.assertRaises(StockError) as raised:
            self.record(MovementType.ADJUSTMENT, 10)
        self.assertIn("nothing to adjust", raised.exception.message_dict["quantity"][0])

    def test_adjustment_cannot_be_negative(self):
        with self.assertRaises(StockError):
            self.record(MovementType.ADJUSTMENT, -1)
        self.assertStock(10)

    # --- integrity --------------------------------------------------------------------

    def test_ledger_sums_to_quantity_on_hand(self):
        self.record(MovementType.STOCK_IN, 20)
        self.record(MovementType.STOCK_OUT, 8)
        self.record(MovementType.ADJUSTMENT, 21)

        ledger_total = sum(self.product.movements.values_list("quantity", flat=True))
        self.assertStock(10 + ledger_total)
        self.assertEqual(self.product.quantity_on_hand, 21)

    def test_product_is_reread_with_select_for_update(self):
        # FOR UPDATE locks the row on PostgreSQL and MySQL; SQLite ignores it (see SqliteLockingTests).
        with mock.patch.object(
            Product.objects, "select_for_update", wraps=Product.objects.select_for_update
        ) as select_for_update:
            self.record(MovementType.STOCK_IN, 1)
        select_for_update.assert_called_once_with()

    def test_balance_is_read_from_the_database_not_a_stale_instance(self):
        stale_copy = Product.objects.get(pk=self.product.pk)  # loaded while stock is 10
        self.record(MovementType.STOCK_OUT, 6)

        # A second clerk still holding the old object cannot oversell or overwrite the balance.
        with self.assertRaises(StockError):
            self.record(MovementType.STOCK_OUT, 6, product=stale_copy)
        self.record(MovementType.STOCK_OUT, 4, product=stale_copy)
        self.assertStock(0)

    def test_failure_after_updating_stock_rolls_everything_back(self):
        with mock.patch.object(StockMovement.objects, "create", side_effect=DatabaseError("disk full")):
            with self.assertRaises(DatabaseError):
                self.record(MovementType.STOCK_IN, 5)
        self.assertStock(10)

    def test_database_rejects_negative_quantity_even_without_the_service(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Product.objects.filter(pk=self.product.pk).update(quantity_on_hand=-1)


@skipUnless(connection.vendor == "sqlite", "SQLite-specific transaction mode")
class SqliteLockingTests(TransactionTestCase):
    """SQLite has no row locks, so the whole movement must hold the database write lock."""

    def test_movement_takes_the_write_lock_when_its_transaction_begins(self):
        product = make_product(quantity=1)
        user = make_user("clerk")
        with CaptureQueriesContext(connection) as queries:
            record_movement(product=product, movement_type=MovementType.STOCK_IN, quantity=1, user=user)
        # A plain (deferred) BEGIN would let two stock-outs read the same balance and then
        # fail with "database is locked" when both try to write.
        self.assertEqual(queries.captured_queries[0]["sql"], "BEGIN IMMEDIATE")
