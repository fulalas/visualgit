import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, GLib, Gdk

from vgit.ui.panel import Panel, popup_menu, row_at_event

COL_MARKUP, COL_NAME, COL_KIND, COL_CURRENT, COL_AHEAD = range(5)


class BranchesPanel(Panel):
    def __init__(self, on_merge_from, on_checkout, on_delete, on_create,
                 on_push, on_selected):
        super().__init__('Branches')
        self.on_selected = on_selected
        self._selected = None
        self._rebuilding = False
        self.on_merge_from = on_merge_from
        self.on_checkout = on_checkout
        self.on_delete = on_delete
        self.on_create = on_create
        self.on_push = on_push

        self.store = Gtk.TreeStore(str, str, str, bool, int)
        self.view = Gtk.TreeView(model=self.store)
        self.view.set_headers_visible(False)
        self.view.set_show_expanders(True)
        column = Gtk.TreeViewColumn('Branch', Gtk.CellRendererText(), markup=COL_MARKUP)
        self.view.append_column(column)
        self.view.connect('button-press-event', self._on_button_press)
        self.view.connect('row-activated', self._on_row_activated)
        self.view.connect('key-press-event', self._on_key_press)
        self.view.get_selection().connect('changed', self._on_selection_changed)
        self.scrolled.add(self.view)

    def set_branches(self, names, current, remote_names=(), ahead=None,
                     selected=None):
        self._rebuilding = True
        try:
            self._fill(names, current, remote_names, ahead or {})
            self._select(selected)
        finally:
            self._rebuilding = False

    def _select(self, name):
        self._selected = None
        if not name:
            return
        for parent in self.store:
            for child in parent.iterchildren():
                if child[COL_NAME] == name:
                    self.view.expand_row(parent.path, False)
                    self.view.get_selection().select_iter(child.iter)
                    self._selected = name
                    return

    def _on_selection_changed(self, selection):
        if self._rebuilding:
            return
        _model, itr = selection.get_selected()
        name = None
        if itr is not None:
            name, kind, _current = self._row_info(itr)
            if kind not in ('local', 'remote'):
                name = None
        if name != self._selected:
            self._selected = name
            self.on_selected(name)

    def _fill(self, names, current, remote_names, ahead):
        self.store.clear()
        shown = list(names)
        if current and current not in shown:
            shown.insert(0, current)

        local_parent = self.store.append(None, [
            '<b>Local Branches (%d)</b>' % len(shown), '', 'local-header',
            False, 0])
        for name in shown:
            is_current = name == current
            escaped = GLib.markup_escape_text(name)
            markup = '<b>▸ %s</b>' % escaped if is_current else escaped
            count = ahead.get(name, 0)
            if count:
                markup += (' <span size="small" foreground="#ff9800">(%d)</span>'
                           % count)
            self.store.append(local_parent, [markup, name, 'local', is_current,
                                              count])

        remotes = {}
        for ref in remote_names:
            remote, _, short = ref.partition('/')
            if not short:
                continue
            remotes.setdefault(remote, []).append(ref)
        for remote in sorted(remotes):
            parent = self.store.append(None, [
                '<b>%s (%d)</b>' % (GLib.markup_escape_text(remote),
                                    len(remotes[remote])), '', 'header', False, 0])
            for ref in sorted(remotes[remote], key=str.lower, reverse=True):
                short = ref.partition('/')[2]
                self.store.append(parent, [
                    GLib.markup_escape_text(short), ref, 'remote', False, 0])

        self.view.expand_row(self.store.get_path(local_parent), False)

    def _row_info(self, itr):
        row = self.store[itr]
        return row[COL_NAME], row[COL_KIND], row[COL_CURRENT]

    def _on_row_activated(self, view, path, _column):
        itr = self.store.get_iter(path)
        name, kind, is_current = self._row_info(itr)
        if kind in ('local', 'remote') and not is_current:
            self.on_checkout(name, kind)

    def _on_key_press(self, view, event):
        if event.keyval != Gdk.KEY_Delete:
            return False
        model, itr = view.get_selection().get_selected()
        if itr is None:
            return False
        name, kind, is_current = self._row_info(itr)
        if kind not in ('local', 'remote') or is_current:
            return False
        self.on_delete(name, kind)
        return True

    def _on_button_press(self, view, event):
        if event.type != Gdk.EventType.BUTTON_PRESS or event.button != 3:
            return False
        itr = row_at_event(view, event)
        if itr is None:
            return True
        name, kind, is_current = self._row_info(itr)
        if kind == 'local-header':
            popup_menu(view, event, [('Create branch...', self.on_create)])
            return True
        if kind == 'header':
            return True
        entries = []
        if not is_current:
            entries += [
                ('Checkout', lambda: self.on_checkout(name, kind)),
                ('Merge from', lambda: self.on_merge_from(name)),
                ('Delete...', lambda: self.on_delete(name, kind)),
            ]
        if kind == 'local' and self.store[itr][COL_AHEAD]:
            entries.append(('Push', lambda: self.on_push(name)))
        if entries:
            popup_menu(view, event, entries)
        return True
