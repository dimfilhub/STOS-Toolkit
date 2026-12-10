"""Smoke test of the Qt window, run without a screen (offscreen platform)."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import Qt
    from stos_toolkit import sprite_editor
    from stos_toolkit.sprite_editor import MainWindow
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_draw_with_mouse_and_undo(self):
        w = MainWindow()
        w.canvas.colour = 5
        pos = QPoint(2 * w.canvas.zoom + 3, 3 * w.canvas.zoom + 3)   # pixel (2, 3)
        QTest.mousePress(w.canvas, Qt.LeftButton, Qt.NoModifier, pos)
        QTest.mouseRelease(w.canvas, Qt.LeftButton, Qt.NoModifier, pos)
        self.assertEqual(w.model.pick(2, 3), 5)
        self.assertTrue(w.model.dirty)
        w.undo()
        self.assertIsNone(w.model.pick(2, 3))

    def test_rectangle_by_dragging(self):
        w = MainWindow()
        w.set_tool("frect")
        w.canvas.colour = 3
        z = w.canvas.zoom
        QTest.mousePress(w.canvas, Qt.LeftButton, Qt.NoModifier, QPoint(1 * z + 2, 1 * z + 2))
        QTest.mouseMove(w.canvas, QPoint(4 * z + 2, 3 * z + 2))
        QTest.mouseMove(w.canvas, QPoint(3 * z + 2, 2 * z + 2))   # drag back: preview shrinks
        QTest.mouseRelease(w.canvas, Qt.LeftButton, Qt.NoModifier, QPoint(3 * z + 2, 2 * z + 2))
        self.assertEqual(w.model.pick(3, 2), 3)
        self.assertIsNone(w.model.pick(4, 3))                     # earlier preview was undone
        w.undo()
        self.assertIsNone(w.model.pick(1, 1))

    def test_flip_menu_action(self):
        w = MainWindow()
        w.model.set_pixel(0, 0, 4)
        w.sprite_op("flip_horizontal")()
        self.assertEqual(w.model.pick(15, 0), 4)

    def test_select_copy_paste_move(self):
        w = MainWindow()
        z = w.canvas.zoom
        w.model.set_pixel(2, 2, 5)
        w.model.set_pixel(3, 2, 6)
        w.set_tool("select")

        def at(x, y):
            return QPoint(x * z + 2, y * z + 2)
        # drag a box around the two pixels
        QTest.mousePress(w.canvas, Qt.LeftButton, Qt.NoModifier, at(1, 1))
        QTest.mouseMove(w.canvas, at(4, 3))
        QTest.mouseRelease(w.canvas, Qt.LeftButton, Qt.NoModifier, at(4, 3))
        self.assertEqual(w.canvas.selection, (1, 1, 4, 3))
        # copy, then paste at the corner of a new selection
        w.copy_selection()
        w.canvas.selection = (8, 8, 8, 8)
        w.paste()
        self.assertEqual(w.model.pick(9, 9), 5)
        self.assertEqual(w.model.pick(10, 9), 6)
        self.assertEqual(w.canvas.tool, "select")
        # now drag the pasted box 2 pixels left: pixels move, nothing is left behind
        QTest.mousePress(w.canvas, Qt.LeftButton, Qt.NoModifier, at(9, 9))
        QTest.mouseMove(w.canvas, at(7, 9))
        QTest.mouseRelease(w.canvas, Qt.LeftButton, Qt.NoModifier, at(7, 9))
        self.assertEqual(w.model.pick(7, 9), 5)
        self.assertIsNone(w.model.pick(9, 9))
        # cut removes pixels, undo brings them back
        w.cut_selection()
        self.assertIsNone(w.model.pick(7, 9))
        w.undo()
        self.assertEqual(w.model.pick(7, 9), 5)

    def test_copy_palette_and_load_lines(self):
        w = MainWindow()
        w.copy_palette_line()
        text = QApplication.clipboard().text()
        self.assertTrue(text.startswith("PALETTE $000,"))
        w.model.path = "/some/folder/balls.mbk"
        w.copy_load_lines()
        first, second = QApplication.clipboard().text().split("\n")
        self.assertEqual(first, 'load "C:\\CODE\\BALLS.MBK"')
        self.assertEqual(second, text)

    def test_sheet_dialog_counts_cells(self):
        from stos_toolkit.sprite_editor import SheetImportDialog
        d = SheetImportDialog(None, (64, 32))
        d.cell_w.setValue(16)
        d.cell_h.setValue(16)
        self.assertEqual(d.count.text(), "Grid: 8 cells")        # 4 columns x 2 rows
        d.spacing.setValue(1)
        d.margin.setValue(1)
        # 3 columns ((64-1+1)//17) x 1 row ((32-1+1)//17)
        self.assertEqual(d.count.text(), "Grid: 3 cells")

    def test_new_sprite_updates_list(self):
        w = MainWindow()
        w.model.add_sprite(2, 8)
        w.refresh_all()
        self.assertEqual(w.list.count(), 2)

    def test_preview_shows_whole_sprite_with_hotspot_at_the_feet(self):
        # a 48x48 sprite with its hotspot at the bottom used to be cut off at the top
        from PySide6.QtGui import QColor
        w = MainWindow()
        w.model.resize_sprite(3, 48)
        w.model.draw_rect(0, 0, 47, 47, 5, filled=True)
        w.model.sprite.hot_x, w.model.sprite.hot_y = 24, 48
        w.refresh_all()
        w.preview.show_frame()
        image = w.preview.view.pixmap().toImage()
        colour = image.pixelColor(0, 0)                 # the background
        filled = sum(image.pixelColor(x, y) != colour
                     for x in range(image.width()) for y in range(image.height()))
        z = 3                                           # 48 rows at zoom 3 fit in the 160-pixel view
        self.assertEqual(filled, (48 * z) ** 2 + 1)     # every sprite pixel, plus the red hotspot dot

    def test_buttons_work_after_opening_a_file(self):
        # the buttons used to stay connected to the model the window started with
        import tempfile
        from PySide6.QtWidgets import QPushButton
        from stos_toolkit.sprite_model import EditorModel
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "TEST.MBK")
            bank = EditorModel()
            bank.set_pixel(0, 0, 5)                     # one pixel top-left, to see the flip
            bank.save(path)
            w = MainWindow()
            self.assertTrue(w.load(path))
        buttons = {b.text(): b for b in w.findChildren(QPushButton)}
        buttons["Duplicate"].click()
        self.assertEqual(len(w.model.sprites), 2)
        self.assertEqual(w.list.count(), 2)
        flip = next(a for a in w.findChildren(type(w.menuBar().actions()[0]))
                    if a.text() == "Flip horizontally")
        flip.trigger()
        self.assertIsNone(w.model.pick(0, 0))
        self.assertEqual(w.model.pick(w.model.sprite.width - 1, 0), 5)

    def test_numbers_from_one_and_zoom_fits(self):
        w = MainWindow()
        w.model.add_sprite(1, 200)
        w.model.select(1)                           # 200 rows do not fit at the old zoom 16
        w.refresh_all()
        self.assertTrue(w.list.item(0).text().startswith("1 "))
        self.assertEqual((w.preview.first.value(), w.preview.last.value()), (1, 2))
        self.assertEqual(w.preview.frame_range(), (0, 1))
        w.show()
        QApplication.processEvents()
        view = w.scroll.viewport().size()
        self.assertLessEqual(w.canvas.height(), view.height())
        w.hide()


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class SizeDialogTests(unittest.TestCase):
    def test_one_dialog_gives_width_and_height(self):
        from unittest import mock
        dialog = sprite_editor.SizeDialog(None, "New sprite", "Add sprite", 1, 16)
        self.assertEqual(dialog.sizes(), (1, 16))
        dialog.width_box.setValue(3)
        dialog.height_box.setValue(48)
        self.assertEqual(dialog.sizes(), (3, 48))
        self.assertIn("48 x 48 pixels", dialog.pixels.text())
        w = sprite_editor.MainWindow()
        count = len(w.model.sprites)
        with mock.patch.object(sprite_editor, "ask_size", return_value=(2, 8)):
            w.new_sprite()
            self.assertEqual((w.model.sprite.width_words, w.model.sprite.height), (2, 8))
            w.resize_sprite()
        self.assertEqual(len(w.model.sprites), count + 1)
        with mock.patch.object(sprite_editor, "ask_size", return_value=None):      # cancelled: nothing changes
            w.new_sprite()
        self.assertEqual(len(w.model.sprites), count + 1)


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class ZoomPanTests(unittest.TestCase):
    def setUp(self):
        from PySide6.QtCore import QPoint
        self.QPoint = QPoint
        self.w = sprite_editor.MainWindow()
        self.w.resize(700, 500)
        self.w.show()
        self.w.model.resize_sprite(4, 64)                                   # 64 x 64 pixels
        self.w.zoom_box.setValue(10)

    def test_zoom_steps_grow_and_stop_at_the_limits(self):
        seen = []
        self.w.canvas.zoom_requested.connect(lambda z, _p: seen.append(z))
        self.w.canvas.zoom_step(1, self.QPoint(0, 0))
        self.w.canvas.zoom_step(-1, self.QPoint(0, 0))                      # (from 12 now)
        self.assertEqual(seen, [12, 10])
        self.w.zoom_box.setValue(40)
        self.w.canvas.zoom_step(1, self.QPoint(0, 0))                       # already the biggest: nothing
        self.assertEqual(seen, [12, 10])

    def test_zoom_keeps_the_pixel_under_the_mouse(self):
        h, v = self.w.scroll.horizontalScrollBar(), self.w.scroll.verticalScrollBar()
        h.setValue(100)
        v.setValue(80)
        pos = self.QPoint(300, 250)                                         # sprite pixel (30, 25)
        in_view = pos - self.QPoint(h.value(), v.value())
        self.w.zoom_at(20, pos)
        self.assertEqual(self.w.canvas.zoom, 20)
        self.assertEqual(self.QPoint(600, 500) - self.QPoint(h.value(), v.value()), in_view)

    def test_space_and_drag_pans(self):
        from PySide6.QtCore import QPointF
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtCore import QEvent
        h = self.w.scroll.horizontalScrollBar()
        h.setValue(100)
        canvas = self.w.canvas
        canvas._space = True
        def mouse(kind, x, buttons):
            return QMouseEvent(kind, QPointF(x, 10), QPointF(x, 10), Qt.LeftButton, buttons, Qt.NoModifier)
        before = [row[:] for row in canvas.model.sprite.pixels] if hasattr(canvas.model.sprite, "pixels") else None
        canvas.mousePressEvent(mouse(QEvent.MouseButtonPress, 200, Qt.LeftButton))
        canvas.mouseMoveEvent(mouse(QEvent.MouseMove, 150, Qt.LeftButton))
        canvas.mouseReleaseEvent(mouse(QEvent.MouseButtonRelease, 150, Qt.NoButton))
        self.assertEqual(h.value(), 150)                                    # dragged 50 left: the view moves 50 right
        if before is not None:
            self.assertEqual(canvas.model.sprite.pixels, before)            # nothing was drawn


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class UndoNameTests(unittest.TestCase):
    def test_edit_menu_says_what_undo_and_redo_do(self):
        w = sprite_editor.MainWindow()
        w.refresh_all()
        self.assertEqual(w.undo_action.text(), "Undo")
        self.assertFalse(w.undo_action.isEnabled())                         # nothing to undo yet
        flip = next(a for a in w.sprite_menu.actions() if a.text() == "Flip horizontally")
        flip.trigger()
        self.assertEqual(w.undo_action.text(), "Undo flip")
        self.assertTrue(w.undo_action.isEnabled())
        w.undo()
        self.assertEqual(w.redo_action.text(), "Redo flip")
        self.assertEqual(w.undo_action.text(), "Undo")
        w.redo()
        self.assertEqual(w.undo_action.text(), "Undo flip")

    def test_tools_and_list_operations_have_names(self):
        w = sprite_editor.MainWindow()
        w.model.add_sprite(1, 16)
        w.refresh_all()
        self.assertEqual(w.undo_action.text(), "Undo new sprite")
        w.model.begin_edit(sprite_editor.TOOL_UNDO_NAMES["frect"])
        w.update_title()
        self.assertEqual(w.undo_action.text(), "Undo filled rectangle")
