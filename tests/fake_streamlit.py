"""A strict stand-in for the Streamlit API, used to execute every dashboard page in tests without a
browser or the streamlit package. Each function mirrors the real signature (so a wrong keyword fails
here exactly as it would on Streamlit Cloud) and checks argument types the real API rejects.
Rendered elements are recorded in `calls` for assertions.
"""
from __future__ import annotations

import types

import pandas as pd

calls: list[tuple[str, tuple, dict]] = []
choices: dict[str, object] = {}          # selectbox label -> value to return


class StopPage(Exception):
    pass


def _rec(name, *a, **k):
    calls.append((name, a, k))


def reset(borrower=None):
    calls.clear()
    choices.clear()
    session_state.clear()
    if borrower:
        choices["Borrower"] = borrower


class _SessionState(dict):
    def __getattr__(self, k):
        try:
            return self[k]
        except KeyError as e:
            raise AttributeError(k) from e

    def __setattr__(self, k, v):
        self[k] = v


session_state = _SessionState()


def _text(name):
    def f(body, *args, unsafe_allow_html=False, help=None, anchor=None, divider=False, icon=None, width=None):
        assert isinstance(body, str), f"{name} needs str, got {type(body)}"
        _rec(name, body)
    return f


title = _text("title")
header = _text("header")
subheader = _text("subheader")
caption = _text("caption")
markdown = _text("markdown")
info = _text("info")
warning = _text("warning")
success = _text("success")
error = _text("error")


def write(*args, unsafe_allow_html=False):
    _rec("write", *args)


def divider():
    _rec("divider")


def set_page_config(page_title=None, page_icon=None, layout="centered", initial_sidebar_state="auto", menu_items=None):
    assert layout in ("centered", "wide")
    _rec("set_page_config", page_title)


def stop():
    raise StopPage()


def _metric_value(v, what):
    ok = v is None or isinstance(v, (int, float, str)) and not isinstance(v, bool)
    assert ok, f"metric {what} has unsupported type {type(v)}"


def metric(label, value, delta=None, delta_color="normal", help=None, label_visibility="visible"):
    assert isinstance(label, str)
    _metric_value(value, "value")
    _metric_value(delta, "delta")
    assert delta_color in ("normal", "inverse", "off")
    _rec("metric", label, value)


def image(image, caption=None, width=None, clamp=False, channels="RGB", output_format="auto"):
    assert isinstance(image, (bytes, bytearray)) and image[:8] == b"\x89PNG\r\n\x1a\n", "image must be PNG bytes"
    _rec("image", len(image))


def dataframe(data=None, width=None, height=None, *, hide_index=None, column_order=None, column_config=None,
              key=None, on_select="ignore", selection_mode="multi-row"):
    from pandas.io.formats.style import Styler
    assert isinstance(data, (pd.DataFrame, pd.Series, Styler)), f"dataframe got {type(data)}"
    df = data.data if isinstance(data, Styler) else data
    if isinstance(df, pd.DataFrame):
        assert df.columns.is_unique, f"duplicate columns {list(df.columns)}"
    _rec("dataframe", df.shape)


table = dataframe


def selectbox(label, options, index=0, format_func=str, key=None, help=None, on_change=None, args=None, kwargs=None,
              *, placeholder="Choose an option", disabled=False, label_visibility="visible"):
    options = list(options)
    for o in options:
        assert isinstance(format_func(o), str)
    v = choices.get(label, options[index])
    assert v in options
    _rec("selectbox", label, v)
    return v


def slider(label, min_value=None, max_value=None, value=None, step=None, format=None, key=None, help=None,
           on_change=None, args=None, kwargs=None, *, disabled=False, label_visibility="visible"):
    assert min_value <= value <= max_value, f"slider {label}: {value} outside [{min_value}, {max_value}]"
    assert all(isinstance(x, float) for x in (min_value, max_value, value, step)) or \
        all(isinstance(x, int) for x in (min_value, max_value, value, step)), f"slider {label}: mixed numeric types"
    _rec("slider", label, value)
    return choices.get(label, value)


def download_button(label, data, file_name=None, mime=None, key=None, help=None, on_click=None, args=None,
                    kwargs=None, *, type="secondary", icon=None, disabled=False):
    assert isinstance(data, (str, bytes)) and len(data) > 0
    _rec("download_button", label, file_name)
    return False


class _Ctx:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def __getattr__(self, name):
        return globals()[name]


def columns(spec, *, gap="small", vertical_alignment="top"):
    n = spec if isinstance(spec, int) else len(spec)
    return [_Ctx() for _ in range(n)]


def tabs(labels):
    assert all(isinstance(x, str) for x in labels)
    return [_Ctx() for _ in labels]


def expander(label, expanded=False, *, icon=None):
    return _Ctx()


def container(height=None, *, border=None, key=None):
    return _Ctx()


def cache_data(func=None, *, ttl=None, max_entries=None, show_spinner=True, persist=None, hash_funcs=None):
    if func is None:
        return lambda f: f
    return func


cache_resource = cache_data


def _col(label=None, *, width=None, help=None, disabled=None, required=None, default=None, **kw):
    return {"label": label}


column_config = types.SimpleNamespace(CheckboxColumn=_col, NumberColumn=_col, TextColumn=_col, ProgressColumn=_col)
