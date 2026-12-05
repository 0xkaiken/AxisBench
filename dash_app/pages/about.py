"""About page -- what AxisBench is today and where it is heading."""

from __future__ import annotations

import dash
from dash import Input, Output, callback, html

from dash_app.components.chrome import page_header
from utils.i18n import normalize_ui_locale, translate_ui

dash.register_page(__name__, path="/about", title="About - AxisBench")


PILLARS = ["project", "trail", "open"]

# (family, [(technique, key), ...]) — family drives the accent color.
TECHNIQUE_FAMILIES = [
    ("thermal", [("DSC", "dsc"), ("TGA", "tga"), ("DTA", "dta")]),
    ("spectral", [("FTIR", "ftir"), ("Raman", "raman")]),
    ("diffraction", [("XRD", "xrd")]),
]

STEPS = ["import", "process", "analyze", "compare", "report"]

NOW_ITEMS = ["techniques", "libraries", "literature", "reports", "private", "lab"]
NEXT_ITEMS = ["ai", "depth"]

REPO_URL = "https://github.com/0xkaiken/AxisBench"

# (name, used-for key). Names are proper nouns and stay untranslated.
DATA_SOURCES = [
    ("Open Specy", "ftir_raman"),
    ("ROD", "raman"),
    ("COD", "xrd"),
    ("Materials Project", "xrd"),
    ("OpenAlex", "literature"),
]


def _loc(locale_data: str | None) -> str:
    return normalize_ui_locale(locale_data)


def _t(loc: str, key: str) -> str:
    return translate_ui(loc, f"dash.about.{key}")


def _section(loc: str, key: str, children: list, *, extra_class: str = "") -> html.Section:
    return html.Section(
        [
            html.Div(
                [
                    html.Span(_t(loc, f"{key}.eyebrow"), className="ab-eyebrow"),
                    html.H3(_t(loc, f"{key}.title"), className="ab-title"),
                ],
                className="ab-section-head",
            ),
            *children,
        ],
        className=f"ab-section {extra_class}".strip(),
    )


def _pillars(loc: str) -> html.Div:
    return html.Div(
        [
            html.Div(
                [
                    html.Span(f"{idx:02d}", className="ab-pillar-index"),
                    html.H4(_t(loc, f"pillar.{key}.title"), className="ab-pillar-title"),
                    html.P(_t(loc, f"pillar.{key}.copy"), className="ab-pillar-copy"),
                ],
                className="ab-pillar",
            )
            for idx, key in enumerate(PILLARS, start=1)
        ],
        className="ab-pillars",
    )


def _techniques(loc: str) -> list:
    groups = [
        html.Div(
            [
                html.Div(_t(loc, f"tech.family.{family}"), className="ab-family-label"),
                html.Div(
                    [
                        html.Div(
                            [
                                html.Span(name, className="ab-tech-code"),
                                html.P(_t(loc, f"tech.{key}"), className="ab-tech-copy"),
                            ],
                            className="ab-tech",
                        )
                        for name, key in techniques
                    ],
                    className="ab-tech-row",
                ),
            ],
            className=f"ab-family ab-family--{family}",
        )
        for family, techniques in TECHNIQUE_FAMILIES
    ]
    return [
        html.Div(groups, className="ab-families"),
        html.P(
            [html.Strong(_t(loc, "tech.also_label")), " ", _t(loc, "tech.also")],
            className="ab-tech-also",
        ),
    ]


def _steps(loc: str) -> html.Ol:
    return html.Ol(
        [
            html.Li(
                [
                    html.Span(str(idx), className="ab-step-number"),
                    html.Div(
                        [
                            html.Div(_t(loc, f"step.{key}.title"), className="ab-step-title"),
                            html.P(_t(loc, f"step.{key}.copy"), className="ab-step-copy"),
                        ]
                    ),
                ],
                className="ab-step",
            )
            for idx, key in enumerate(STEPS, start=1)
        ],
        className="ab-steps",
    )


def _roadmap_column(loc: str, key: str, items: list[str], icon: str) -> html.Div:
    return html.Div(
        [
            html.Div(_t(loc, f"roadmap.{key}.label"), className="ab-roadmap-label"),
            html.Ul(
                [
                    html.Li(
                        [
                            html.I(className=f"bi {icon} ab-roadmap-icon", **{"aria-hidden": "true"}),
                            html.Span(_t(loc, f"roadmap.{key}.{item}")),
                        ]
                    )
                    for item in items
                ],
                className="ab-roadmap-list",
            ),
        ],
        className=f"ab-roadmap-col ab-roadmap-col--{key}",
    )


def _roadmap(loc: str) -> html.Div:
    return html.Div(
        [
            _roadmap_column(loc, "now", NOW_ITEMS, "bi-check2"),
            _roadmap_column(loc, "next", NEXT_ITEMS, "bi-arrow-right"),
        ],
        className="ab-roadmap",
    )


def _sources(loc: str) -> list:
    return [
        html.P(_t(loc, "sources.copy"), className="ab-lead"),
        html.Ul(
            [
                html.Li(
                    [
                        html.Span(name, className="ab-source-name"),
                        html.Span(_t(loc, f"sources.use.{use}"), className="ab-source-use"),
                    ],
                    className="ab-source",
                )
                for name, use in DATA_SOURCES
            ],
            className="ab-sources",
        ),
    ]


def _notice(loc: str) -> html.Div:
    return html.Div(
        [
            html.I(className="bi bi-info-circle ab-notice-icon", **{"aria-hidden": "true"}),
            html.Div(
                [
                    html.Div(_t(loc, "notice.title"), className="ab-notice-title"),
                    html.P(_t(loc, "notice.copy"), className="mb-0"),
                ]
            ),
        ],
        className="ab-notice",
    )


def _footer_links(loc: str) -> html.Div:
    return html.Div(
        [
            html.A(_t(loc, "links.github"), href=REPO_URL, target="_blank", rel="noopener noreferrer", className="ab-link"),
            html.A(_t(loc, "links.license"), href=f"{REPO_URL}/blob/main/LICENSE", target="_blank", rel="noopener noreferrer", className="ab-link"),
        ],
        className="ab-links",
    )


def _render_about_page(loc: str) -> html.Div:
    return html.Div(
        [
            page_header(
                _t(loc, "header.title"),
                _t(loc, "header.subtitle"),
                badge=_t(loc, "header.badge"),
            ),
            html.Div(
                [
                    html.P(_t(loc, "intro"), className="ab-intro"),
                    _pillars(loc),
                    _section(loc, "tech", _techniques(loc)),
                    _section(loc, "flow", [_steps(loc)]),
                    _section(loc, "roadmap", [_roadmap(loc)]),
                    _section(loc, "sources", _sources(loc)),
                    _notice(loc),
                    _footer_links(loc),
                ],
                className="ab-content",
            ),
        ],
        className="about-page",
    )


layout = html.Div(html.Div(id="about-page-slot"))


@callback(
    Output("about-page-slot", "children"),
    Input("ui-locale", "data"),
)
def render_about_page(locale_data):
    return _render_about_page(_loc(locale_data))
