import plotly.graph_objects as go

from ui.components import plot_builder


def test_apply_plot_display_settings_respects_user_layout_preferences():
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=[4000, 3000, 2000], y=[0.1, 0.4, 0.2], mode="lines+markers", name="Spectrum"))

    plot_builder.apply_plot_display_settings(
        fig,
        {
            "legend_mode": "hidden",
            "compact": True,
            "show_grid": False,
            "show_spikes": False,
            "line_width_scale": 1.4,
            "marker_size_scale": 1.5,
            "reverse_x_axis": True,
        },
        title="Configured Spectrum",
    )

    assert fig.layout.showlegend is False
    assert fig.layout.height == 520
    assert fig.layout.xaxis.showgrid is False
    assert fig.layout.yaxis.showgrid is False
    assert fig.layout.xaxis.showspikes is False
    assert fig.layout.yaxis.showspikes is False
    assert fig.layout.xaxis.autorange == "reversed"
    assert float(fig.data[0].line.width) > 2.0
    assert float(fig.data[0].marker.size) >= 10.0


def test_apply_plot_display_settings_supports_locked_axis_ranges():
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=[50, 500, 1500, 3000], y=[5.0, 15.0, 9.0, 3.0], mode="lines", name="Spectrum"))

    plot_builder.apply_plot_display_settings(
        fig,
        {
            "x_range_enabled": True,
            "x_min": 100.0,
            "x_max": 1800.0,
            "y_range_enabled": True,
            "y_min": 2.0,
            "y_max": 18.0,
        },
    )

    assert list(fig.layout.xaxis.range) == [100.0, 1800.0]
    assert list(fig.layout.yaxis.range) == [2.0, 18.0]


def test_create_thermal_plot_keeps_show_spikes_false_after_legacy_config_wrapper():
    fig = plot_builder.create_thermal_plot(
        [25, 50, 75],
        [1.0, 1.4, 1.1],
        display_settings={"show_spikes": False},
    )

    assert fig.layout.xaxis.showspikes is False
    assert fig.layout.yaxis.showspikes is False
    assert fig.layout.meta["plot_display_settings"]["show_spikes"] is False
