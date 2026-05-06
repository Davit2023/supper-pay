(function () {
  "use strict";

  function init() {
    if (typeof jQuery === "undefined" || !jQuery.fn.DataTable) return;

    var $ = jQuery;

    $(".admin-dt").each(function () {
      var el = this;
      if ($.fn.dataTable.isDataTable(el)) return;

      var noPage = el.getAttribute("data-admin-dt-no-page") === "1";
      var appsList = el.getAttribute("data-admin-dt-apps-list") === "1";
      var usersList = el.getAttribute("data-admin-dt-users") === "1";

      var opts = {
        pageLength: 25,
        lengthMenu: [
          [10, 25, 50, 100, -1],
          [10, 25, 50, 100, "All"],
        ],
        order: [],
        autoWidth: false,
        scrollX: true,
        paging: true,
        searching: true,
        info: true,
        lengthChange: true,
        language: {
          search: "_INPUT_",
          searchPlaceholder: "Search…",
          lengthMenu: "Rows _MENU_",
          info: "Showing _START_–_END_ of _TOTAL_",
          infoEmpty: "No rows",
          infoFiltered: "(filtered from _MAX_ total)",
          zeroRecords: "No matching rows",
          paginate: { first: "«", last: "»", next: "›", previous: "‹" },
        },
        dom:
          '<"admin-dt-toolbar admin-dt-toolbar--modern"lf>rt<"admin-dt-footer admin-dt-footer--modern"ip>',
      };

      if (noPage) {
        opts.paging = false;
        opts.info = false;
        opts.lengthChange = false;
        opts.dom =
          '<"admin-dt-toolbar admin-dt-toolbar--modern admin-dt-toolbar--search-only"f>rt';
      }

      if (usersList) {
        opts.dom =
          '<"admin-dt-toolbar admin-dt-toolbar--modern admin-dt-toolbar--users"lf>rt<"admin-dt-footer admin-dt-footer--modern"ip>';
        opts.columnDefs = [{ orderable: false, targets: -1 }];
      }

      if (appsList) {
        /* No scrollX/scrollY — avoids DataTables' extra 0-height sizing header row */
        opts.scrollX = false;
        opts.columnDefs = [{ orderable: false, targets: -1 }];
        opts.dom =
          '<"admin-apps-dt-filter-host"f>rt<"admin-dt-footer admin-dt-footer--modern admin-apps-dt-footer admin-dt-footer--apps-flat"ipl>';
        opts.initComplete = function () {
          var api = this.api();
          var $wrap = $(api.table().container());
          var $host = $wrap.find(".admin-apps-dt-filter-host").first();
          var $filter = $wrap.find(".dataTables_filter").first();
          var $mount = $("#adminAppsSearchMount");
          if ($mount.length && $filter.length) {
            $mount.append($filter);
          }
          $host.remove();
        };
      }

      $(el).DataTable(opts);
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
