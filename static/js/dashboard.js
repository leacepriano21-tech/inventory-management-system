// Draws the "stock movement, last 7 days" bar chart from data the view
// embeds with Django's json_script filter (no inline JavaScript needed).
(function () {
  "use strict";

  const dataElement = document.getElementById("movement-chart-data");
  const canvas = document.getElementById("movement-chart");
  if (!dataElement || !canvas || typeof Chart === "undefined") {
    return;
  }

  const data = JSON.parse(dataElement.textContent);

  new Chart(canvas, {
    type: "bar",
    data: {
      labels: data.labels,
      datasets: [
        {
          label: "Stock in",
          data: data.stock_in,
          backgroundColor: "rgba(25, 135, 84, 0.8)",
          borderRadius: 4,
        },
        {
          label: "Stock out",
          data: data.stock_out,
          backgroundColor: "rgba(220, 53, 69, 0.8)",
          borderRadius: 4,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      scales: {
        y: { beginAtZero: true, ticks: { precision: 0 } },
        x: { grid: { display: false } },
      },
      plugins: {
        legend: { position: "bottom" },
      },
    },
  });
})();
