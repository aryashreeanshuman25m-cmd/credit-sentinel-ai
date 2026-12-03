# Screener exports drop folder

Place Screener.in "Export to Excel" workbooks here, one per company:

    DBL_20261203.xlsx
    PNCINFRA_20261203.xlsx
    ASHOKA_20261203.xlsx
    KEC_20261203.xlsx
    KPIL_20261203.xlsx

Committing a new file here starts the **refresh_results** workflow, which parses the
exports and recomputes every indicator and the CDPS. Refresh these files within a week
of each quarterly results announcement.
