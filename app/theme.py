"""Design tokens shared by the status window (and mirrored in the approval page CSS)."""

THEMES = {
    "dark": {
        "bg": "#0B0F19", "surface": "#131A2A", "surface2": "#1B2436", "border": "#263247",
        "text": "#E7EBF3", "muted": "#8C97AB", "faint": "#5D6880",
        "primary": "#6366F1", "primary_hover": "#7B7EF6", "on_primary": "#FFFFFF",
        "danger": "#EF4444", "danger_hover": "#F26464", "on_danger": "#FFFFFF",
        "ghost_hover": "#222D43",
        "success": "#22C55E", "warning": "#F5A524", "error": "#F05252",
        "code": "#A5B4FC", "chip_ok_bg": "#13291F", "chip_ro_bg": "#2A2414",
    },
    "light": {
        "bg": "#F4F6FB", "surface": "#FFFFFF", "surface2": "#F1F4FA", "border": "#E1E6EF",
        "text": "#0F172A", "muted": "#5B6578", "faint": "#94A0B4",
        "primary": "#4F46E5", "primary_hover": "#4338CA", "on_primary": "#FFFFFF",
        "danger": "#DC2626", "danger_hover": "#B91C1C", "on_danger": "#FFFFFF",
        "ghost_hover": "#E8ECF4",
        "success": "#16A34A", "warning": "#C27803", "error": "#DC2626",
        "code": "#4338CA", "chip_ok_bg": "#E6F6EC", "chip_ro_bg": "#FCF3E1",
    },
}


def mix(c1, c2, t):
    """Blend two #RRGGBB colours (t=0 -> c1, t=1 -> c2)."""
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{int(a[i] + (b[i] - a[i]) * t):02X}" for i in range(3))


def colorref(hex_color):
    """#RRGGBB -> Windows COLORREF (0x00BBGGRR)."""
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return (b << 16) | (g << 8) | r
