// Ctrl+/: the keyboard shortcuts of Tâches (in Plume, Ctrl+1… change module: the views keep their cards).
import "components"

ShortcutSheet {
    property bool viewKeys: true
    title: app.t.shortcuts_title
    groups: [
        { title: app.t.sc_general, keys: [
            ["Ctrl+N", app.t.sc_new], ["Ctrl+Shift+N", app.t.sc_new_list], ["Ctrl+F", app.t.sc_search],
            ["Ctrl+,", app.t.sc_settings]].concat(viewKeys ? [["Ctrl+1 … 4", app.t.sc_views]] : []).concat([
            ["Ctrl+Shift+F", app.t.sc_flag], ["Ctrl+T", app.t.sc_today], ["F5", app.t.sc_refresh],
            ["Ctrl+/", app.t.sc_help], ["Ctrl+W", app.t.sc_close]]) },
        { title: app.t.sc_in_list, keys: [
            ["↑ ↓", ""], ["Space", app.t.sc_done], ["Enter", app.t.sc_rename], ["Delete", app.t.sc_delete],
            ["Tab · Shift+Tab", app.t.sc_indent], ["Alt+↑ · Alt+↓", app.t.sc_move], ["Ctrl+I", app.t.sc_details],
            ["Ctrl+A", app.t.sc_all], ["Escape", app.t.sc_escape]].filter(k => k[1] !== "") }
    ]
}
