// The keyboard shortcuts of Courrier, Agenda or Contacts (Ctrl+/ or F1, and « ? » in Courrier as in Orneos Mail), then those that
// work everywhere in Plume. The keys are bound in Main.qml, MailView.qml, Composer.qml, CalendarView.qml and
// ContactsView.qml: change both together. The other modules have their own sheet.
ShortcutSheet {
    title: plume.t.pal_shortcuts
    readonly property var t: plume.t
    groups: {
        const own = plume.module === "calendar" ? calendar() : plume.module === "contacts" ? contacts() : mailKeys()
        const everywhere = [["Ctrl+,", t.settings], ["Ctrl+/ · F1", t.kb_help]]
        if (!plume.edition)
            everywhere.unshift(["Ctrl+K", t.kb_palette], ["Ctrl+1 … " + Math.min(9, plume.modules.length), t.kb_modules], ["Ctrl+J", t.ornis_beside])
        return own.concat([{ title: t.kb_everywhere, keys: everywhere }])
    }
    function mailKeys() {
        return [
            { title: t.kb_reading, keys: [["J · K", t.kb_prev_next], ["R", t.reply], ["Maj+R", t.reply_all], ["F", t.forward],
                ["Ctrl+Maj+F", t.find_in_message], ["Ctrl+P", t.print_message.replace("…", "")], ["Ctrl++ · Ctrl+- · Ctrl+0", t.kb_zoom], ["Échap", t.kb_close_message]] },
            { title: t.kb_sort, keys: [["E · A", t.archive], ["Suppr", t.delete], ["M", t.move_to], ["S", t.kb_star], ["U", t.kb_unread], ["1 … 5", t.kb_tags],
                ["Ctrl+clic", t.kb_select], ["Maj+clic", t.kb_select_range], ["Ctrl+Z", t.kb_undo]] },
            { title: t.kb_writing, keys: [["C · Ctrl+N", t.new_message], ["Ctrl+Entrée", t.kb_send], ["Ctrl+Maj+C · Ctrl+Maj+B", t.kb_cc],
                ["Ctrl+B · Ctrl+I · Ctrl+U", t.kb_format], ["Ctrl+K", t.fmt_link], ["Ctrl+Maj+V", t.kb_paste_plain]] },
            { title: t.kb_find, keys: [["/ · Ctrl+F", t.kb_find], ["F5", t.kb_refresh]] }
        ]
    }
    function calendar() {
        return [
            { title: t.kb_views, keys: [["T", t.today], ["J · K", t.kb_period], ["D · W · M · A", t.kb_view_modes], ["/ · Ctrl+F", t.kb_find]] },
            { title: t.kb_events, keys: [["Ctrl+N", t.new_event], ["Entrée", t.kb_create_here], ["F2", t.kb_rename], ["Ctrl+C · Ctrl+V", t.kb_copy_paste],
                ["Ctrl+D", t.cal_dup_next_day], ["Alt+↑ · Alt+↓", t.kb_move_time], ["Alt+← · Alt+→", t.kb_move_day], ["Suppr", t.delete],
                ["Ctrl+clic", t.kb_select], ["Ctrl+A", t.select_all], ["Ctrl+Z · Ctrl+Maj+Z", t.kb_undo_redo]] }
        ]
    }
    function contacts() {
        return [{ title: t.contacts, keys: [["Ctrl+N", t.new_contact], ["Ctrl+E · Entrée", t.edit_contact], ["Ctrl+F", t.kb_find], ["Suppr", t.delete],
                  ["Ctrl+clic", t.kb_select], ["Maj+clic", t.kb_select_range], ["Ctrl+A", t.select_all], ["A … Z", t.kb_letter], ["Ctrl+Z", t.kb_undo]] }]
    }
}
