"""Headless regression checks for shared-WSI threshold comparison."""
import csv
import os
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
import tempfile
import time
from pathlib import Path
from unittest.mock import patch
import numpy as np
from PIL import Image
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W, QtTest
from viewer import Window
from engine import reconstruct, render

app = W.QApplication([])
window = Window()
window.resize(1400,940)
window.show()
app.processEvents()
tab = window.tabs.currentWidget()

def settle():
    deadline = time.monotonic()+15
    while time.monotonic()<deadline:
        app.processEvents()
        QtTest.QTest.qWait(20)
        if not tab.busy and not tab.timer.isActive():
            app.processEvents()
            return
    raise AssertionError('Comparison processing did not finish: '+tab.status.text())

def linked():
    app.processEvents()
    assert abs(tab.view.transform().m11()-tab.view_b.transform().m11())<1e-8
    centers = [view.mapToScene(view.viewport().rect().center()) for view in (tab.view,tab.view_b)]
    assert abs(centers[0].x()-centers[1].x())<2,centers
    assert abs(centers[0].y()-centers[1].y())<2,centers

with tempfile.TemporaryDirectory(prefix='wsi_comparison_') as folder:
    folder = Path(folder)
    mapping = folder/'slide.csv'
    mapping.write_text('Imgs,distance,Labels\n1_1.png,600,0\n1_3.png,900,0\n')
    tab.paths = {'base':'slide.png','mask':'slide_mask.png','csv':str(mapping)}
    tab.base = np.full((640,960,3),180,np.uint8)
    tab.mask = np.full((640,960),255,np.uint8)
    tab.display_base(True)
    with patch('viewer.reconstruct',wraps=reconstruct) as reconstruct_spy:
        tab.build()
        settle()
        tab.compare.setChecked(True)
        settle()
        assert reconstruct_spy.call_count==1
    assert tab.lower_b.value()==tab.lower.value() and tab.upper_b.value()==tab.upper.value()
    assert tab.image_frames[1].isVisible()
    np.testing.assert_array_equal(tab.overlay_b,tab.overlay_composite)
    linked()
    original_a = tab.overlay_composite
    with patch('viewer.render',wraps=render) as render_spy:
        tab.lower_b.setValue(700)
        tab.upper_b.setValue(800)
        settle()
        assert render_spy.call_count==1
    assert tab.overlay_composite is original_a
    np.testing.assert_array_equal(tab.overlay_b,render(tab.base,tab.mask,tab.distance,tab.blur,700,800,tab.opacity.value()))
    assert 'Setting A: 100.000%' in tab.status.text() and 'Setting B: 50.000%' in tab.status.text()
    print('PASS: one reconstruction, independent thresholds, cached A render and separate anomaly results')

    tab.view_b.set_zoom_percentage(175)
    QtTest.QTest.qWait(30)
    linked()
    for view in (tab.view,tab.view_b):
        view.horizontalScrollBar().setValue(view.horizontalScrollBar().maximum()//3)
        view.verticalScrollBar().setValue(view.verticalScrollBar().maximum()//3)
        linked()
    click = tab.view_b.viewport().rect().center()
    QtTest.QTest.mouseClick(tab.view_b.viewport(),C.Qt.LeftButton,pos=click)
    point = tab.view_b.zoom_point
    tab.zoom_field.setFocus()
    tab.zoom_field.selectAll()
    QtTest.QTest.keyClicks(tab.zoom_field,'200')
    QtTest.QTest.keyClick(tab.zoom_field,C.Qt.Key_Return)
    assert tab.view_b.hasFocus() and not tab.zoom_field.hasFocus()
    QtTest.QTest.qWait(30)
    linked()
    center = tab.view_b.mapToScene(tab.view_b.viewport().rect().center())
    assert abs(center.x()-point.x())<2 and abs(center.y()-point.y())<2
    tab.view_b.setFocus()
    before = tab.lower_b.value()
    QtTest.QTest.keyClick(tab.view_b,C.Qt.Key_L)
    settle()
    assert tab.lower_b.value()==before-1 and tab.lower.value()==500
    QtTest.QTest.keyClick(tab.view_b,C.Qt.Key_F)
    QtTest.QTest.qWait(30)
    linked()
    assert tab.view.auto_fit and tab.view_b.auto_fit
    print('PASS: bidirectional zoom/pan, typed zoom at B selection, B shortcuts and shared Fit')

    with patch('viewer.render',side_effect=AssertionError('Overlay toggles must use caches')):
        tab.show_overlay.setChecked(False)
        assert not tab.view.overlay_item.isVisible() and not tab.view_b.overlay_item.isVisible()
        tab.show_overlay.setChecked(True)
        assert tab.view.overlay_item.isVisible() and tab.view_b.overlay_item.isVisible()
    tab.view_b.setFocus()
    tab.opacity.setFocus()
    tab.opacity.selectAll()
    with patch('viewer.render',wraps=render) as typed_render:
        for fragment in ('0','.','7','5'):
            QtTest.QTest.keyClicks(tab.opacity,fragment)
            QtTest.QTest.qWait(220)
            assert typed_render.call_count==0
        QtTest.QTest.keyClick(tab.opacity,C.Qt.Key_Return)
        assert tab.view_b.hasFocus() and not tab.opacity.hasFocus()
        settle()
        assert typed_render.call_count==2
    assert tab.opacity.value()==.75
    with patch.object(tab,'preview',wraps=tab.preview) as immediate_preview:
        QtTest.QTest.keyClick(tab.view_b,C.Qt.Key_Period,C.Qt.ShiftModifier)
        immediate_preview.assert_called_once()
        assert not tab.timer.isActive()
    settle()
    assert tab.opacity.value()==.8
    print('PASS: typed opacity waits for Enter and returns focus to B; opacity shortcut still applies immediately')

    tab.opacity.setValue(.4)
    settle()
    for view,lower,upper in [(tab.view,tab.lower,tab.upper),(tab.view_b,tab.lower_b,tab.upper_b)]:
        expected = render(tab.base,tab.mask,tab.distance,tab.blur,lower.value(),upper.value(),.4)
        actual = tab.overlay_composite if view is tab.view else tab.overlay_b
        np.testing.assert_array_equal(actual,expected)

    output = folder/'comparison.png'
    with patch.object(W.QFileDialog,'getSaveFileName',return_value=(str(output),'')):
        tab.save()
    notice=window.copy_notice
    assert notice.isVisible() and notice.text()=='Visualization and metadata saved'
    assert notice.timer.isActive() and notice.timer.interval()==5000
    results=tab.status.text()
    assert 'Setting A:' in results and 'Setting B:' in results
    QtTest.QTest.qWait(5300)
    assert notice.isHidden() and tab.status.text()==results
    with patch.object(W.QFileDialog,'getSaveFileName',return_value=(str(output),'')):
        tab.save()
    tab.status.setText('A newer status message')
    notice.timer.stop()
    notice.fade_to(0.)
    QtTest.QTest.qWait(200)
    assert tab.status.text()=='A newer status message'
    tab.update_results()
    print('PASS: five-second save popup preserves results and newer status messages')
    image = np.array(Image.open(output))
    np.testing.assert_array_equal(image[:,:960],tab.overlay_composite)
    np.testing.assert_array_equal(image[:,960:],tab.overlay_b)
    with (folder/'comparison_metadata.csv').open(newline='',encoding='utf-8') as handle:
        metadata = next(csv.DictReader(handle))
    assert metadata['lower_threshold_b']=='699.0' and metadata['upper_threshold_b']=='800.0'
    settings = folder/'settings.csv'
    with patch.object(W.QFileDialog,'getSaveFileName',return_value=(str(settings),'')):
        window.export()
    with settings.open(newline='',encoding='utf-8') as handle:
        rows = list(csv.DictReader(handle))
    assert [row['setting'] for row in rows]==['A','B']
    assert rows[1]['LT']=='699.0'
    print('PASS: shared opacity/visibility, side-by-side PNG with both settings, and settings CSV')

    tab.upper_b.setValue(600)
    settle()
    assert 'setting B' in tab.status.text() and tab.composite is None
    with patch.object(W.QFileDialog,'getSaveFileName') as blocked_save:
        tab.save()
        blocked_save.assert_not_called()
    tab.upper_b.setValue(800)
    settle()
    saved_b = (tab.lower_b.value(),tab.upper_b.value())
    tab.compare.setChecked(False)
    settle()
    assert not tab.image_frames[1].isVisible() and not tab.setting_b_group.isVisible()
    assert 'Setting B:' not in tab.status.text()
    tab.compare.setChecked(True)
    settle()
    assert (tab.lower_b.value(),tab.upper_b.value())==saved_b
    linked()
    print('PASS: invalid B thresholds block export; toggling comparison preserves both settings')
    tab.view.set_zoom_percentage(160)
    QtTest.QTest.qWait(30)
    tab.compare.setChecked(False)
    settle()
    assert abs(tab.view.transform().m11()-1.6)<1e-8
    tab.compare.setChecked(True)
    settle()
    linked()
    assert abs(tab.view.transform().m11()-1.6)<1e-8
    print('PASS: manual zoom survives leaving and returning to comparison')

    tab.lower_b.setFocus()
    tab.lower_b.selectAll()
    QtTest.QTest.keyClicks(tab.lower_b,'720')
    QtTest.QTest.keyClick(tab.lower_b,C.Qt.Key_Return)
    settle()
    assert tab.view_b.hasFocus() and tab.lower_b.value()==720
    tab.lower_b.setValue(730)
    tab.timer.stop()
    with patch.object(tab,'run') as held_job:
        tab.preview()
        old_result=held_job.call_args.args[0]()
    tab.busy=True
    tab.lower_b.setValue(740)
    tab.compare.setChecked(False)
    tab.rendered(old_result)
    settle()
    assert not tab.compare.isChecked() and 'Setting B:' not in tab.status.text()
    tab.compare.setChecked(True)
    settle()
    np.testing.assert_array_equal(tab.overlay_b,render(tab.base,tab.mask,tab.distance,tab.blur,740,800,tab.opacity.value()))
    print('PASS: Enter returns focus to B; stale renders cannot overwrite newer settings or mode changes')

    before=tab.view_b.transform().m11()
    wheel=G.QWheelEvent(C.QPointF(30,30),C.QPointF(30,30),C.QPoint(),C.QPoint(0,120),C.Qt.NoButton,C.Qt.ControlModifier,C.Qt.NoScrollPhase,False)
    W.QApplication.sendEvent(tab.view_b.viewport(),wheel)
    QtTest.QTest.qWait(30)
    assert abs(tab.view_b.transform().m11()-before*1.2)<1e-8
    linked()
    assert tab.active_view is tab.view_b
    print('PASS: Ctrl+wheel on B updates shared zoom and selects B for threshold shortcuts')

    tab.view.setFocus()
    QtTest.QTest.keyClick(tab.view,C.Qt.Key_C)
    settle()
    assert not tab.compare.isChecked()
    QtTest.QTest.keyClick(tab.view,C.Qt.Key_C,C.Qt.ShiftModifier)
    settle()
    assert tab.compare.isChecked()
    tab.lower.setFocus()
    QtTest.QTest.keyClick(tab.lower,C.Qt.Key_C)
    assert tab.compare.isChecked()
    repeat=G.QKeyEvent(C.QEvent.KeyPress,C.Qt.Key_C,C.Qt.NoModifier,'c',True,1)
    tab.view.setFocus()
    W.QApplication.sendEvent(tab.view,repeat)
    assert tab.compare.isChecked()
    settle()
    print('PASS: C/c toggles comparison, respects text editing and ignores auto-repeat')
    tab.compare.setChecked(False)
    settle()
    tab.opacity.setFocus()
    tab.opacity.selectAll()
    QtTest.QTest.keyClicks(tab.opacity,'0.65')
    QtTest.QTest.keyClick(tab.opacity,C.Qt.Key_Enter)
    assert tab.view.hasFocus() and not tab.opacity.hasFocus()
    settle()
    assert tab.opacity.value()==.65
    np.testing.assert_array_equal(tab.overlay_composite,render(tab.base,tab.mask,tab.distance,tab.blur,tab.lower.value(),tab.upper.value(),.65))
    print('PASS: typed opacity also commits on keypad Enter and returns focus in single-view mode')

window.close()
