//! Window geometry persistence (`settings.json` key `window`).
//!
//! The format matches the Python implementation exactly:
//!
//! ```json
//! {"maximized": false, "width": 1280, "height": 800, "x": 100, "y": 80}
//! ```
//!
//! Parsing/validation and the on/off-screen decision are pure functions so
//! they can be unit-tested without a real window or monitor. The Tauri
//! helpers at the bottom only translate between physical and logical units
//! and call those pure functions.

use serde_json::{json, Map, Value};
use tauri::{LogicalPosition, Monitor, WebviewWindow};

pub const DEFAULT_WIDTH: f64 = 1280.0;
pub const DEFAULT_HEIGHT: f64 = 800.0;
pub const MIN_WIDTH: f64 = 760.0;
pub const MIN_HEIGHT: f64 = 480.0;

/// Win32 cannot represent larger window dimensions; also protects against a
/// corrupt settings file containing an absurd (but finite) number.
const MAX_DIMENSION: f64 = 32767.0;

/// A window needs at least this much of its rectangle visible on some monitor
/// in both directions; otherwise it is treated as unreachable and moved back
/// to the primary monitor.
const MIN_VISIBLE: f64 = 100.0;

/// Geometry stored in `settings["window"]`.
#[derive(Debug, Clone, PartialEq)]
pub struct WindowState {
    pub maximized: bool,
    pub width: f64,
    pub height: f64,
    pub x: Option<f64>,
    pub y: Option<f64>,
}

impl Default for WindowState {
    fn default() -> Self {
        WindowState {
            maximized: false,
            width: DEFAULT_WIDTH,
            height: DEFAULT_HEIGHT,
            x: None,
            y: None,
        }
    }
}

impl WindowState {
    /// Read `settings["window"]`, falling back to the Python defaults when it
    /// is missing, not an object, or contains invalid fields.
    pub fn from_settings(settings: &Value) -> Self {
        match settings.get("window").and_then(Value::as_object) {
            Some(map) => Self::from_map(map),
            None => Self::default(),
        }
    }

    /// Field-by-field validation. Wrong types and non-finite numbers are
    /// ignored; dimensions are clamped to a usable range.
    pub fn from_map(map: &Map<String, Value>) -> Self {
        let maximized = map
            .get("maximized")
            .and_then(Value::as_bool)
            .unwrap_or(false);

        let width = finite_number(map.get("width"))
            .filter(|value| *value > 0.0)
            .map(clamp_width)
            .unwrap_or(DEFAULT_WIDTH);
        let height = finite_number(map.get("height"))
            .filter(|value| *value > 0.0)
            .map(clamp_height)
            .unwrap_or(DEFAULT_HEIGHT);

        // A position needs both coordinates; a lone x or y is ignored.
        let (x, y) = match (finite_number(map.get("x")), finite_number(map.get("y"))) {
            (Some(x), Some(y)) => (Some(x), Some(y)),
            _ => (None, None),
        };

        WindowState {
            maximized,
            width,
            height,
            x,
            y,
        }
    }

    /// Value written back under `settings["window"]`. Numbers are rounded to
    /// integers like the Python version; `x`/`y` are `null` only when the
    /// real geometry could not be read.
    pub fn to_json(&self) -> Value {
        json!({
            "maximized": self.maximized,
            "width": rounded(self.width),
            "height": rounded(self.height),
            "x": self.x.map(rounded),
            "y": self.y.map(rounded),
        })
    }
}

fn finite_number(value: Option<&Value>) -> Option<f64> {
    value
        .and_then(Value::as_f64)
        .filter(|value| value.is_finite())
}

fn clamp_width(value: f64) -> f64 {
    value.clamp(MIN_WIDTH, MAX_DIMENSION)
}

fn clamp_height(value: f64) -> f64 {
    value.clamp(MIN_HEIGHT, MAX_DIMENSION)
}

fn rounded(value: f64) -> Value {
    json!(value.round() as i64)
}

/// Axis-aligned rectangle in logical (DPI-independent) units.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct LogicalRect {
    pub x: f64,
    pub y: f64,
    pub width: f64,
    pub height: f64,
}

impl LogicalRect {
    fn right(&self) -> f64 {
        self.x + self.width
    }

    fn bottom(&self) -> f64 {
        self.y + self.height
    }

    /// Overlapping width/height with `other`, or `None` when they do not
    /// intersect at all.
    fn overlap(&self, other: &LogicalRect) -> Option<(f64, f64)> {
        let left = self.x.max(other.x);
        let top = self.y.max(other.y);
        let right = self.right().min(other.right());
        let bottom = self.bottom().min(other.bottom());
        if right > left && bottom > top {
            Some((right - left, bottom - top))
        } else {
            None
        }
    }

    /// True when at least [`MIN_VISIBLE`] logical pixels in both directions
    /// lie on `monitor`.
    pub fn visible_on(&self, monitor: &LogicalRect) -> bool {
        match self.overlap(monitor) {
            Some((width, height)) => width >= MIN_VISIBLE && height >= MIN_VISIBLE,
            None => false,
        }
    }

    /// Same size, centered on `monitor`.
    pub fn centered_on(&self, monitor: &LogicalRect) -> LogicalRect {
        LogicalRect {
            x: monitor.x + (monitor.width - self.width) / 2.0,
            y: monitor.y + (monitor.height - self.height) / 2.0,
            width: self.width,
            height: self.height,
        }
    }
}

/// Move `rect` back to the primary monitor when no monitor shows enough of
/// it (for example after the monitor it was on was unplugged).
///
/// When monitor information is unavailable the rectangle is returned as-is;
/// the OS will still place the window somewhere usable.
pub fn ensure_visible(
    rect: LogicalRect,
    monitors: &[LogicalRect],
    primary: Option<LogicalRect>,
) -> LogicalRect {
    if monitors.iter().any(|monitor| rect.visible_on(monitor)) {
        return rect;
    }
    match primary {
        Some(primary) => rect.centered_on(&primary),
        None => rect,
    }
}

/// Monitor bounds converted to logical units using that monitor's own scale
/// factor, matching the units used for the window rectangle.
pub fn monitor_rect(monitor: &Monitor) -> LogicalRect {
    let scale = {
        let value = monitor.scale_factor();
        if value.is_finite() && value > 0.0 {
            value
        } else {
            1.0
        }
    };
    let position = monitor.position();
    let size = monitor.size();
    LogicalRect {
        x: position.x as f64 / scale,
        y: position.y as f64 / scale,
        width: size.width as f64 / scale,
        height: size.height as f64 / scale,
    }
}

/// Read the *normal* geometry of `window` in logical units.
///
/// Width/height come from the client area (`inner_size`) because that is what
/// the window builder sets; using the outer size would make the frame grow by
/// a border on every restart. Position is the outer top-left corner, which is
/// what `set_position` expects.
pub fn geometry_of(window: &WebviewWindow) -> Option<WindowState> {
    let scale = window.scale_factor().ok()?;
    if !scale.is_finite() || scale <= 0.0 {
        return None;
    }
    let position = window.outer_position().ok()?;
    let size = window.inner_size().ok()?;
    if size.width == 0 || size.height == 0 {
        return None;
    }
    Some(WindowState {
        maximized: false,
        width: size.width as f64 / scale,
        height: size.height as f64 / scale,
        x: Some(position.x as f64 / scale),
        y: Some(position.y as f64 / scale),
    })
}

/// Apply a saved state to an already-built but still hidden window.
///
/// The saved position is kept when it is reachable; otherwise the window is
/// centered on the primary monitor. Maximizing happens before the caller
/// shows the window.
pub fn place_window(window: &WebviewWindow, state: &WindowState) -> tauri::Result<()> {
    if let (Some(x), Some(y)) = (state.x, state.y) {
        let rect = LogicalRect {
            x,
            y,
            width: state.width,
            height: state.height,
        };
        let monitors: Vec<LogicalRect> = window
            .available_monitors()?
            .iter()
            .map(monitor_rect)
            .collect();
        let primary = window.primary_monitor()?.as_ref().map(monitor_rect);
        let placed = ensure_visible(rect, &monitors, primary);
        window.set_position(LogicalPosition::new(placed.x, placed.y))?;
    }

    if state.maximized {
        window.maximize()?;
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    fn map(value: Value) -> Map<String, Value> {
        value.as_object().expect("object").clone()
    }

    #[test]
    fn missing_window_uses_python_defaults() {
        assert_eq!(
            WindowState::from_settings(&json!({})),
            WindowState::default()
        );
        assert_eq!(
            WindowState::from_settings(&json!({"window": "oops"})),
            WindowState::default()
        );
        let state = WindowState::from_settings(&json!({}));
        assert!(!state.maximized);
        assert_eq!((state.width, state.height), (1280.0, 800.0));
        assert_eq!((state.x, state.y), (None, None));
    }

    #[test]
    fn valid_window_state_is_read_as_written() {
        let state = WindowState::from_settings(&json!({
            "theme": "dark",
            "window": {"maximized": true, "width": 900, "height": 600, "x": -20, "y": 40}
        }));
        assert_eq!(
            state,
            WindowState {
                maximized: true,
                width: 900.0,
                height: 600.0,
                x: Some(-20.0),
                y: Some(40.0),
            }
        );
    }

    #[test]
    fn invalid_fields_are_ignored_not_fatal() {
        let state = WindowState::from_map(&map(json!({
            "maximized": "yes",
            "width": "900",
            "height": null,
            "x": 10,
            "y": "20"
        })));
        assert!(!state.maximized);
        assert_eq!((state.width, state.height), (1280.0, 800.0));
        assert_eq!((state.x, state.y), (None, None));

        // Booleans are not numbers (Python's bool is, serde's is not; the
        // Python loader only persisted real ints here).
        let state = WindowState::from_map(&map(json!({"width": true, "height": false})));
        assert_eq!((state.width, state.height), (1280.0, 800.0));
    }

    #[test]
    fn dimensions_are_clamped_to_a_usable_range() {
        let small = WindowState::from_map(&map(json!({"width": 1, "height": 2})));
        assert_eq!((small.width, small.height), (MIN_WIDTH, MIN_HEIGHT));

        let huge = WindowState::from_map(&map(json!({"width": 1e9, "height": 1e9})));
        assert_eq!((huge.width, huge.height), (MAX_DIMENSION, MAX_DIMENSION));
    }

    #[test]
    fn lone_coordinate_is_not_a_position() {
        let state = WindowState::from_map(&map(json!({"x": 50})));
        assert_eq!((state.x, state.y), (None, None));
    }

    #[test]
    fn json_round_trip_uses_python_format() {
        let state = WindowState {
            maximized: true,
            width: 1000.4,
            height: 700.6,
            x: Some(12.5),
            y: Some(-8.4),
        };
        assert_eq!(
            state.to_json(),
            json!({"maximized": true, "width": 1000, "height": 701, "x": 13, "y": -8})
        );
        // A state with no position (never moved, geometry unreadable) keeps
        // the Python `null` values.
        let state = WindowState::default();
        assert_eq!(state.to_json()["x"], Value::Null);
        assert_eq!(state.to_json()["y"], Value::Null);
    }

    fn rect(x: f64, y: f64, width: f64, height: f64) -> LogicalRect {
        LogicalRect {
            x,
            y,
            width,
            height,
        }
    }

    #[test]
    fn visible_window_is_left_alone() {
        let monitors = vec![rect(0.0, 0.0, 1920.0, 1080.0)];
        let window = rect(200.0, 100.0, 1000.0, 700.0);
        assert_eq!(ensure_visible(window, &monitors, Some(monitors[0])), window);

        // Partially visible is still fine as long as a usable area remains.
        let window = rect(1800.0, 900.0, 1000.0, 700.0);
        assert_eq!(ensure_visible(window, &monitors, Some(monitors[0])), window);
    }

    #[test]
    fn off_screen_window_is_centered_on_primary() {
        let monitors = vec![rect(0.0, 0.0, 1920.0, 1080.0)];
        let window = rect(-50000.0, -50000.0, 1000.0, 700.0);
        let placed = ensure_visible(window, &monitors, Some(monitors[0]));
        assert_eq!(placed, rect(460.0, 190.0, 1000.0, 700.0));
        assert!(placed.visible_on(&monitors[0]));
    }

    #[test]
    fn tiny_visible_sliver_counts_as_off_screen() {
        let monitors = vec![rect(0.0, 0.0, 1920.0, 1080.0)];
        // Only 10 logical pixels stick out on the right edge.
        let window = rect(1910.0, 100.0, 1000.0, 700.0);
        let placed = ensure_visible(window, &monitors, Some(monitors[0]));
        assert_eq!(placed, rect(460.0, 190.0, 1000.0, 700.0));
    }

    #[test]
    fn window_on_secondary_monitor_is_kept() {
        let primary = rect(0.0, 0.0, 1920.0, 1080.0);
        let secondary = rect(1920.0, 0.0, 1920.0, 1080.0);
        let window = rect(2200.0, 100.0, 1000.0, 700.0);
        let placed = ensure_visible(window, &[primary, secondary], Some(primary));
        assert_eq!(placed, window);
    }

    #[test]
    fn no_monitor_information_leaves_rect_unchanged() {
        let window = rect(-50000.0, -50000.0, 1000.0, 700.0);
        assert_eq!(ensure_visible(window, &[], None), window);
    }
}
