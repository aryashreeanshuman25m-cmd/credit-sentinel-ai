"""Credit Sentinel AI pipeline package.

Stage modules (Tracker step in brackets):
  ingest_market   daily prices and index                        [2.4]  implemented
  ingest_screener annual / quarterly statements from exports    [2.1-2.3]
  ingest_events   announcements, ratings, shareholding          [2.5, 2.7, 2.8]
  clean           standardise, integrity checks, panel          [3.1-3.3]
  ratios          ratio suite, cash flow, earnings quality       [4.1-4.4]
  forensic        M, Z'', O, Piotroski F, Dechow F, C, Benford   [4.5-4.7]
  anomaly         Isolation Forest + robust z (A3)               [5.3]
  ai_extract      PDF extraction agent (A1)                      [5.1]
  ai_textflags    text red-flag NLP (A2)                         [5.2]
  scoring         CDPS engine (A4)                               [5.4]  core implemented
  ai_memo         insight and credit-memo agent (A5)             [5.7]
  guard           reliability guard (A6)                         [5.8]  core implemented
  alerts          band change, CDPS +5, knock-outs               [6.7]
"""
__version__ = "0.1.0"
