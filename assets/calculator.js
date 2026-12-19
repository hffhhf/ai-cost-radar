(function () {
  function fmtUSD(n) {
    if (n === 0) return "$0.00";
    if (n < 0.01) return "$" + n.toFixed(4);
    if (n < 10) return "$" + n.toFixed(2);
    return "$" + n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }

  function updateSingleCalc() {
    var box = document.getElementById("single-calc");
    if (!box) return;
    var pIn = parseFloat(box.dataset.in || "0");
    var pOut = parseFloat(box.dataset.out || "0");
    var reqDay = parseFloat(document.getElementById("sc-reqs").value || "0");
    var tokIn = parseFloat(document.getElementById("sc-in").value || "0");
    var tokOut = parseFloat(document.getElementById("sc-out").value || "0");

    var dailyCost = (reqDay * tokIn / 1e6) * pIn + (reqDay * tokOut / 1e6) * pOut;
    var monthlyCost = dailyCost * 30;
    var per1k = ((1000 * tokIn / 1e6) * pIn) + ((1000 * tokOut / 1e6) * pOut);

    document.getElementById("sc-res-month").textContent = fmtUSD(monthlyCost);
    document.getElementById("sc-res-day").textContent = fmtUSD(dailyCost);
    document.getElementById("sc-res-1k").textContent = fmtUSD(per1k);
  }

  function updateCompareCalc() {
    var box = document.getElementById("compare-calc");
    if (!box) return;
    var aIn = parseFloat(box.dataset.ain || "0");
    var aOut = parseFloat(box.dataset.aout || "0");
    var bIn = parseFloat(box.dataset.bin || "0");
    var bOut = parseFloat(box.dataset.bout || "0");
    var nameA = box.dataset.aname || "Model A";
    var nameB = box.dataset.bname || "Model B";

    var reqDay = parseFloat(document.getElementById("cc-reqs").value || "0");
    var tokIn = parseFloat(document.getElementById("cc-in").value || "0");
    var tokOut = parseFloat(document.getElementById("cc-out").value || "0");

    var mA = ((reqDay * tokIn / 1e6) * aIn + (reqDay * tokOut / 1e6) * aOut) * 30;
    var mB = ((reqDay * tokIn / 1e6) * bIn + (reqDay * tokOut / 1e6) * bOut) * 30;

    document.getElementById("cc-res-a").textContent = fmtUSD(mA);
    document.getElementById("cc-res-b").textContent = fmtUSD(mB);
    var diff = Math.abs(mA - mB);
    var winner = mA < mB ? nameA : (mB < mA ? nameB : "Tie");
    var isZh = document.documentElement.lang && document.documentElement.lang.indexOf("zh") === 0;
    if (isZh) {
      document.getElementById("cc-res-save").textContent = winner === "Tie" ? "$0.00（价格持平）" : ("选 " + winner + " 每月省 " + fmtUSD(diff));
    } else {
      document.getElementById("cc-res-save").textContent = winner === "Tie" ? "$0.00" : (fmtUSD(diff) + "/mo with " + winner);
    }
  }

  function updateGlobalCalc() {
    var table = document.getElementById("models-table");
    if (!table) return;
    var reqDayEl = document.getElementById("gc-reqs");
    var tokInEl = document.getElementById("gc-in");
    var tokOutEl = document.getElementById("gc-out");
    var searchEl = document.getElementById("model-search");
    var reqDay = reqDayEl ? parseFloat(reqDayEl.value || "1000") : 1000;
    var tokIn = tokInEl ? parseFloat(tokInEl.value || "1200") : 1200;
    var tokOut = tokOutEl ? parseFloat(tokOutEl.value || "400") : 400;
    var q = searchEl ? searchEl.value.trim().toLowerCase() : "";

    var rows = table.querySelectorAll("tbody tr");
    rows.forEach(function (tr) {
      var pIn = parseFloat(tr.dataset.in || "0");
      var pOut = parseFloat(tr.dataset.out || "0");
      var monthly = ((reqDay * tokIn / 1e6) * pIn + (reqDay * tokOut / 1e6) * pOut) * 30;
      var cell = tr.querySelector(".est-month");
      if (cell) cell.textContent = fmtUSD(monthly);
      if (q) {
        var hay = (tr.dataset.search || "").toLowerCase();
        tr.style.display = hay.indexOf(q) !== -1 ? "" : "none";
      } else {
        tr.style.display = "";
      }
    });
  }

  document.addEventListener("input", function (e) {
    if (e.target.closest("#single-calc")) updateSingleCalc();
    if (e.target.closest("#compare-calc")) updateCompareCalc();
    if (e.target.closest("#global-calc") || e.target.id === "model-search") updateGlobalCalc();
  });

  document.addEventListener("click", function (e) {
    var btn = e.target.closest(".preset-btn");
    if (!btn) return;
    var prefix = btn.dataset.prefix;
    document.getElementById(prefix + "-reqs").value = btn.dataset.reqs;
    document.getElementById(prefix + "-in").value = btn.dataset.in;
    document.getElementById(prefix + "-out").value = btn.dataset.out;
    updateSingleCalc();
    updateCompareCalc();
    updateGlobalCalc();
  });

  updateSingleCalc();
  updateCompareCalc();
  updateGlobalCalc();
})();
