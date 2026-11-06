"""Small regression checks; no input images or mapping files are modified."""
import csv
import os
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
import tempfile
import time
from pathlib import Path
import numpy as np
from PySide6 import QtWidgets as W, QtCore as C, QtGui as G, QtTest
from engine import reconstruct, scores, render
from viewer import APP_VERSION, KeyboardHelpDialog, View, Window, show_preview_window, validate_slide_names
from unittest.mock import patch
from PIL import Image


with tempfile.TemporaryDirectory(prefix='wsi_viewer_test_') as folder:
    path = Path(folder)/'mapping.csv'
    path.write_text('Imgs,distance,Labels\n1_1.png,100,0\n1_2.png,300,0\n2_1.png,900,3\n0_0.png,800,0\n')
    actual,blur,distances,labels,skipped,nonoverlapping = reconstruct(path,(32,32),224,112,40,2.5)
    total = np.zeros((32,32))
    count = np.zeros((32,32))
    expected_blur = np.zeros((32,32),bool)
    for row,col,d,bad in [(1,1,100,False),(1,2,300,False),(2,1,0,True)]:
        y,x = int((row*112-56)/16),int((col*112-56)/16)
        total[y:y+14,x:x+14] += d
        count[y:y+14,x:x+14] += 1
        if bad:
            expected_blur[y:y+14,x:x+14] = True
    np.testing.assert_allclose(actual,total/np.maximum(count,1),atol=1e-10)
    np.testing.assert_array_equal(blur,expected_blur)
    assert skipped==1 and nonoverlapping==1
    np.testing.assert_array_equal(scores(np.array([5,10,15]),10,10),[0,1,1])
    np.testing.assert_allclose(scores(np.array([0,15,30]),10,20),[0,.5,1])
    base=np.full((32,32,3),200,np.uint8)
    mask=np.zeros((32,32),np.uint8)
    mask[4:20,4:20]=255
    image=render(base,mask,actual,blur,100,300,.6)
    np.testing.assert_array_equal(image[mask==0],base[mask==0])
    path.write_text('Imgs,distance,Labels,new_Labels\n1_1.png,100,4,0\n1_2.png,300,0,4\n')
    revised, revised_blur, _, revised_labels, _, _ = reconstruct(path,(32,32))
    assert revised[4,11] == 200  # Revised blur labels do not zero raw distances.
    assert not revised_blur[4,4] and revised_blur[4,11]
    np.testing.assert_array_equal(revised_labels,[0,4])
    print('PASS: revised labels and threshold-analysis distance averaging')
    print('PASS: overlapping rectangles, blur contributions, border skip, thresholds, tissue masking')

with tempfile.TemporaryDirectory(prefix='wsi_patch_count_') as folder:
    path=Path(folder)/'grid.csv'
    rows=[(row,col) for row in range(4) for col in range(4)]
    rows += [(1,1),(3,3)]  # Repeated coordinates must not inflate the count.
    path.write_text('Imgs,distance,Labels\n'+''.join(f'{row}_{col}.png,700,0\n' for row,col in rows))
    *_,count=reconstruct(path,(64,64))
    assert count==4  # 1_1, 1_3, 3_1, 3_3: adjacent tiles are 224 px apart.
    rows=[(1,1),(1,2),(2,1),(3,3),(3,3),(0,1)]
    path.write_text('Imgs,distance,Labels\n'+''.join(f'{row}_{col}.png,700,0\n' for row,col in rows))
    *_,count=reconstruct(path,(64,64))
    assert count==2  # Sparse tissue, duplicates and skipped borders.
    path.write_text('Imgs,distance,Labels\n0_0.png,700,0\n0_1.png,700,0\n1_0.png,700,0\n1_1.png,700,0\n')
    *_,count=reconstruct(path,(64,64),224,224)
    assert count==4  # Already non-overlapping input.
print('PASS: non-overlapping grid count handles overlap, sparse tissue, duplicates, borders and full stride')

app=W.QApplication([])
window=Window()
refresh_actions=[action for action in window.findChild(W.QToolBar).actions() if action.text()=='Refresh preview']
assert bool(refresh_actions)==APP_VERSION.endswith('-dev')
with patch('viewer.APP_VERSION','0.2.0'):
    help_dialog=KeyboardHelpDialog(window)
    assert not any('Refresh' in label.text() for label in help_dialog.findChildren(W.QLabel))
    help_dialog.deleteLater()
with patch.object(KeyboardHelpDialog,'exec',return_value=0) as open_help:
    window.help()
    open_help.assert_called_once()
with patch('viewer.APP_VERSION','0.2.0'), patch.object(window,'refresh_preview') as refresh:
    QtTest.QTest.keyClick(window.tabs.currentWidget().view,C.Qt.Key_R)
    refresh.assert_not_called()

window.show()
app.processEvents()
assert not window.windowIcon().isNull()
assert window.findChild(W.QLabel,'version').text()=='v'+APP_VERSION
tab=window.tabs.currentWidget()
for spin in (tab.lower,tab.upper,tab.opacity):
    for focused in (False,True):
        (spin if focused else tab.view).setFocus()
        previous=spin.value()
        for delta in (-120,120):
            event=G.QWheelEvent(C.QPointF(5,5),C.QPointF(5,5),C.QPoint(),C.QPoint(0,delta),C.Qt.NoButton,C.Qt.NoModifier,C.Qt.NoScrollPhase,False)
            W.QApplication.sendEvent(spin,event)
            assert spin.value()==previous
print('PASS: LT/UT and opacity fields ignore scrolling, with or without focus')
for slider,spin in zip(tab.sliders,(tab.lower,tab.upper)):
    previous=spin.value()
    for focused in (False,True):
        (slider if focused else tab.view).setFocus()
        for delta in (-120,120):
            event=G.QWheelEvent(C.QPointF(5,5),C.QPointF(5,5),C.QPoint(),C.QPoint(0,delta),C.Qt.NoButton,C.Qt.NoModifier,C.Qt.NoScrollPhase,False)
            W.QApplication.sendEvent(slider,event)
            assert spin.value()==previous and slider.value()==round(previous)
    QtTest.QTest.keyClick(slider,C.Qt.Key_Right)
    assert spin.value()==previous+1
    slider.setValue(round(previous))
print('PASS: threshold sliders ignore wheel input and retain keyboard adjustment')
# Filename matching accepts stacked extensions and the mask suffix, in any order.
validate_slide_names({'base':'Study.01.SVS.PNG','mask':'study.01.svs_mask.png','csv':'study.01.csv'})
validate_slide_names({'csv':'study.csv','mask':'study_mask.tiff','base':'study.svs.png'})
for mismatched in ({'base':'a.png','mask':'b_mask.png'},
                   {'mask':'a.svs_mask.png','csv':'b.csv'},
                   {'base':'a.png','csv':'a_extra.csv'}):
    try:
        validate_slide_names(mismatched)
    except ValueError:
        pass
    else:
        raise AssertionError('Mismatched slide accepted')
with tempfile.TemporaryDirectory(prefix='wsi_names_') as folder:
    base=Path(folder)/'study.svs.png'
    wrong=Path(folder)/'other.svs_mask.png'
    Image.fromarray(np.full((32,32,3),180,np.uint8)).save(base)
    Image.fromarray(np.full((32,32),255,np.uint8)).save(wrong)
    with patch.object(W.QFileDialog,'getOpenFileName',return_value=(str(base),'')):
        tab.load('base')
    with patch.object(W.QFileDialog,'getOpenFileName',return_value=(str(wrong),'')), patch.object(W.QMessageBox,'warning') as warning:
        tab.load('mask')
        warning.assert_called_once()
    assert tab.paths=={'base':str(base)} and tab.mask is None
    assert not tab.upload_buttons['mask'].property('loaded')
    assert 'WSI names must match' in tab.status.text()
    tab.paths={}
    tab.base=None
print('PASS: filename matching and rejection before input replacement')
tab.view.setFocus()
QtTest.QTest.keyClick(tab.view,C.Qt.Key_L,C.Qt.ShiftModifier)
assert tab.lower.value()==501
assert abs(tab.upper.value()-580)<.001
QtTest.QTest.keyClick(tab.view,C.Qt.Key_L,C.Qt.ControlModifier)
assert tab.lower.value()==501 and tab.upper.value()==580
assert not hasattr(tab,'link') and not hasattr(tab,'ratio')
QtTest.QTest.keyClick(tab.view,C.Qt.Key_U,C.Qt.ShiftModifier)
assert tab.upper.value()==581 and tab.lower.value()==501
QtTest.QTest.keyClick(tab.view,C.Qt.Key_H)
assert not tab.show_overlay.isChecked()
QtTest.QTest.keyClick(tab.view,C.Qt.Key_H,C.Qt.ShiftModifier)
assert tab.show_overlay.isChecked()
QtTest.QTest.keyClick(tab.view,C.Qt.Key_Space)
assert tab.show_overlay.isChecked()
QtTest.QTest.keyClick(tab.view,C.Qt.Key_H)
assert not tab.show_overlay.isChecked()
opacity=tab.opacity.value()
QtTest.QTest.keyClick(tab.view,C.Qt.Key_Comma,C.Qt.ShiftModifier)
assert abs(tab.opacity.value()-(opacity-.05))<1e-8
QtTest.QTest.keyClick(tab.view,C.Qt.Key_Period,C.Qt.ShiftModifier)
assert tab.opacity.value()==opacity
tab.opacity.setValue(0)
QtTest.QTest.keyClick(tab.view,C.Qt.Key_Less,C.Qt.ShiftModifier)
assert tab.opacity.value()==0
tab.opacity.setValue(1)
QtTest.QTest.keyClick(tab.view,C.Qt.Key_Greater,C.Qt.ShiftModifier)
assert tab.opacity.value()==1
tab.opacity.setValue(opacity)
with patch('viewer.APP_VERSION','0.2.0-dev'), patch.object(window,'refresh_preview') as refresh:
    QtTest.QTest.keyClick(tab.view,C.Qt.Key_R)
    QtTest.QTest.keyClick(tab.view,C.Qt.Key_R,C.Qt.ShiftModifier)
    assert refresh.call_count==2
    tab.lower.setFocus()
    QtTest.QTest.keyClick(tab.lower,C.Qt.Key_R)
    QtTest.QTest.keyClick(tab.lower,C.Qt.Key_Comma,C.Qt.ShiftModifier)
    assert refresh.call_count==2 and tab.opacity.value()==opacity
tab.view.setFocus()
print('PASS: opacity shortcuts respect limits and text entry; R/r triggers dev refresh')
window.add()
other=window.tabs.currentWidget()
assert other.lower.value()==500 and other.upper.value()==580 and tab.lower.value()==501
first_close=window.tabs.tabBar().tabButton(0,W.QTabBar.RightSide).findChild(W.QToolButton,'tabClose')
second_close=window.tabs.tabBar().tabButton(1,W.QTabBar.RightSide).findChild(W.QToolButton,'tabClose')
assert first_close.isHidden() and not second_close.isHidden()
window.tabs.setCurrentIndex(0)
assert not first_close.isHidden() and second_close.isHidden()
window.tabs.setCurrentIndex(1)
save_action=next(action for action in window.findChild(W.QToolBar).actions() if action.text()=='Save visualization PNG')
with patch.object(other,'save') as save_other, patch.object(tab,'save') as save_first:
    save_action.trigger()
    save_other.assert_called_once()
    save_first.assert_not_called()
window.close_tab(1)
assert window.tabs.currentWidget() is tab
assert not first_close.isHidden()
with patch.object(tab,'save') as save_first:
    save_action.trigger()
    save_first.assert_called_once()
print('PASS: toolbar PNG export always targets the active WSI tab')
tab.lower.setFocus()
old=tab.lower.value()
QtTest.QTest.keyClick(tab.lower,C.Qt.Key_L)
assert tab.lower.value()==old
tab.timer.stop()
with tempfile.TemporaryDirectory(prefix='wsi_preview_test_') as folder:
    path=Path(folder)/'mapping.csv'
    path.write_text('Imgs,distance,Labels\n1_1.png,700,0\n1_2.png,900,0\n')
    tab.base=np.full((32,32,3),180,np.uint8)
    tab.mask=np.full((32,32),255,np.uint8)
    tab.paths={'base':'mapping.svs.png','mask':'mapping.svs_mask.png','csv':str(path)}
    tab.upper.setValue(700)
    tab.build()
    assert tab.processing_timer.isActive() and not tab.processing_bar.isHidden()
    assert 'Reconstructing' in tab.processing_label.text()
    tab.lower.setValue(640)  # Threshold edits must not discard an in-flight build.
    deadline=time.monotonic()+15
    while (tab.busy or tab.timer.isActive() or tab.composite is None) and time.monotonic()<deadline:
        app.processEvents()
        QtTest.QTest.qWait(20)
    assert tab.composite is not None,tab.status.text()
    assert not tab.busy
    assert not tab.processing_timer.isActive() and tab.processing_bar.isHidden()
    assert 'Non-overlapping patches: 1' in tab.status.text()
    tab.lower.setValue(650)
    deadline=time.monotonic()+15
    while (tab.busy or tab.timer.isActive()) and time.monotonic()<deadline:
        app.processEvents()
        QtTest.QTest.qWait(20)
    assert not tab.busy and not tab.timer.isActive()
    tab.show_overlay.setChecked(True)
    for spin, text, key in [(tab.lower,'600',C.Qt.Key_Return),(tab.upper,'950',C.Qt.Key_Enter)]:
        spin.setFocus()
        spin.selectAll()
        QtTest.QTest.keyClicks(spin,text)
        QtTest.QTest.keyClick(spin,key)
        assert tab.view.hasFocus() and not spin.hasFocus()
        deadline=time.monotonic()+15
        while (tab.busy or tab.timer.isActive()) and time.monotonic()<deadline:
            app.processEvents()
            QtTest.QTest.qWait(20)
        assert spin.value()==float(text)
        assert not tab.busy and not tab.timer.isActive()
        np.testing.assert_array_equal(tab.composite,render(tab.base,tab.mask,tab.distance,tab.blur,tab.lower.value(),tab.upper.value(),tab.opacity.value()))
    assert '100.000%' in tab.status.text()
    cached = tab.overlay_composite
    revision = tab.revision
    with patch('viewer.render',side_effect=AssertionError('Toggle must reuse cached images')):
        for _ in range(10):
            tab.show_overlay.setChecked(False)
            assert tab.composite is tab.base
            assert not tab.view.overlay_item.isVisible()
            tab.show_overlay.setChecked(True)
            assert tab.composite is cached
            assert tab.view.overlay_item.isVisible()
        assert tab.revision==revision and not tab.timer.isActive() and not tab.busy
    tab.lower.setValue(610)
    tab.timer.stop()
    tab.preview()
    assert tab.busy
    assert 'Rendering heatmap' in tab.processing_label.text()
    assert not tab.processing_label.isHidden()
    tab.show_overlay.setChecked(False)
    assert tab.composite is tab.base and not tab.view.overlay_item.isVisible()
    deadline=time.monotonic()+15
    while (tab.busy or tab.timer.isActive()) and time.monotonic()<deadline:
        app.processEvents()
        QtTest.QTest.qWait(20)
    assert not tab.busy and not tab.timer.isActive()
    assert tab.composite is tab.base and not tab.view.overlay_item.isVisible()
    output=Path(folder)/'hidden.png'
    with patch.object(W.QFileDialog,'getSaveFileName',return_value=(str(output),'')) as save_dialog:
        tab.save()
    assert save_dialog.call_args.args[2]=='mapping_LT610_UT950.png'
    np.testing.assert_array_equal(np.array(Image.open(output)),tab.base)
    metadata_path=Path(folder)/'hidden_metadata.csv'
    with metadata_path.open(newline='',encoding='utf-8') as handle:
        metadata=next(csv.DictReader(handle))
    assert metadata['base_image']=='mapping.svs.png'
    assert metadata['application_version']==APP_VERSION
    assert 'thresholds_linked' not in metadata and 'threshold_ratio' not in metadata
    assert metadata['lower_threshold']=='610.0' and metadata['upper_threshold']=='950.0'
    assert metadata['overlay_visible']=='False' and metadata['number_of_patches']=='1'
    assert metadata['total_csv_patches']=='2'
    tab.show_overlay.setChecked(True)
    np.testing.assert_array_equal(tab.composite,render(tab.base,tab.mask,tab.distance,tab.blur,tab.lower.value(),tab.upper.value(),tab.opacity.value()))
    print('PASS: cached overlay toggles, visibility during rendering, named export metadata')
    print('PASS: Enter commits LT/UT and renders latest thresholds')
    print('PASS: background CSV reconstruction, preview completion, threshold refresh')
# Leaving a threshold field commits it; let that final preview finish.
tab.view.setFocus()
app.processEvents()
deadline=time.monotonic()+15
while (tab.busy or tab.timer.isActive()) and time.monotonic()<deadline:
    app.processEvents()
    QtTest.QTest.qWait(20)
assert not tab.busy and not tab.timer.isActive()
assert not tab.processing_timer.isActive() and tab.processing_bar.isHidden()
saved_opacity=tab.opacity.value()
tab.view.setFocus()
with patch.object(tab,'run') as render_job:
    QtTest.QTest.keyClick(tab.view,C.Qt.Key_Period,C.Qt.ShiftModifier)
    render_job.assert_called_once()
    assert not tab.timer.isActive()
    revision,(images,keys)=render_job.call_args.args[0]()
    array=images[0]
    assert revision==tab.revision
    np.testing.assert_array_equal(array,render(tab.base,tab.mask,tab.distance,tab.blur,tab.lower.value(),tab.upper.value(),tab.opacity.value()))
old_revision=tab.revision
tab.busy=True
tab.step_opacity(-1)
tab.step_opacity(-1)
assert tab.immediate_preview_pending and not tab.timer.isActive()
with patch.object(tab,'run') as render_job:
    tab.rendered((old_revision,tab.base))
    render_job.assert_called_once()
    assert not tab.timer.isActive() and not tab.immediate_preview_pending
    revision,(images,keys)=render_job.call_args.args[0]()
    array=images[0]
    assert revision==tab.revision
    np.testing.assert_array_equal(array,render(tab.base,tab.mask,tab.distance,tab.blur,tab.lower.value(),tab.upper.value(),tab.opacity.value()))
tab.opacity.setValue(saved_opacity)
tab.preview()
deadline=time.monotonic()+15
while tab.busy and time.monotonic()<deadline:
    app.processEvents()
    QtTest.QTest.qWait(20)
assert not tab.busy
print('PASS: opacity shortcut starts immediately and renders latest queued opacity without debounce')
for text,percentage in [('125',125),('50',50)]:
    tab.zoom_field.setFocus()
    tab.zoom_field.selectAll()
    QtTest.QTest.keyClicks(tab.zoom_field,text)
    QtTest.QTest.keyClick(tab.zoom_field,C.Qt.Key_Return)
    assert abs(tab.view.transform().m11()*100-percentage)<1e-8
    assert tab.zoom_field.value()==percentage
tab.view.fit()
assert abs(tab.zoom_field.value()-tab.view.transform().m11()*100)<=.051
print('PASS: typed zoom percentage applies on Enter and synchronizes with fit')
tab.view.display(np.zeros((2000,2000,3),np.uint8),True)
app.processEvents()
position=tab.view.mapFromScene(C.QPointF(1200,1100))
QtTest.QTest.mouseClick(tab.view.viewport(),C.Qt.LeftButton,pos=position)
selected=tab.view.zoom_point
assert selected is not None
tab.zoom_field.setFocus()
tab.zoom_field.selectAll()
QtTest.QTest.keyClicks(tab.zoom_field,'125')
QtTest.QTest.keyClick(tab.zoom_field,C.Qt.Key_Return)
app.processEvents()
center=tab.view.mapToScene(tab.view.viewport().rect().center())
assert abs(center.x()-selected.x())<2 and abs(center.y()-selected.y())<2,(center,selected)
assert abs(tab.view.transform().m11()-1.25)<1e-8
tab.view.fit()
assert tab.view.zoom_point is None
print('PASS: typed zoom centres the clicked image location; Fit clears the location')
fit_view=View()
fit_view.display(np.zeros((800,1600,3),np.uint8),True)
fit_view.resize(900,500)
fit_view.show()
QtTest.QTest.qWait(30)
def check_fitted(view):
    mapped=view.mapFromScene(view.item.sceneBoundingRect()).boundingRect()
    assert view.viewport().rect().adjusted(-1,-1,1,1).contains(mapped),(mapped,view.viewport().rect())
    scale=view.transform().m11()
    view.fit_to_viewport()
    assert abs(view.transform().m11()-scale)<1e-8
check_fitted(fit_view)
first_scale=fit_view.transform().m11()
fit_view.resize(500,350)
QtTest.QTest.qWait(30)
check_fitted(fit_view)
assert fit_view.transform().m11()<first_scale
fit_view.set_zoom_percentage(150)
fit_view.resize(800,500)
QtTest.QTest.qWait(30)
assert abs(fit_view.transform().m11()-1.5)<1e-8
fit_view.hide()
fit_view.fit()
fit_view.resize(650,400)
fit_view.show()
QtTest.QTest.qWait(30)
check_fitted(fit_view)
fit_view.close()
print('PASS: default Fit follows initial layout, resize and hidden-view activation; manual zoom is preserved')

with patch.object(W.QMessageBox,'warning'):
    tab.processing_label.show()
    tab.processing_bar.show()
    tab.processing_timer.start()
    tab.error('Test processing error')
    assert not tab.processing_timer.isActive() and tab.processing_bar.isHidden()
with patch('viewer.APP_VERSION','0.2.0-dev'), patch.object(C.QProcess,'startDetached',return_value=(True,123)) as restart, patch.object(window,'close') as close_preview:
    window.refresh_preview()
    restart.assert_called_once()
    args=restart.call_args.args[1]
    assert args[1]=='--preview-geometry'
    assert C.QByteArray.fromBase64(args[2].encode('ascii'))==window.saveGeometry()
    close_preview.assert_called_once()
with patch('viewer.APP_VERSION','0.2.0-dev'), patch.object(C.QProcess,'startDetached',return_value=(False,0)), patch.object(window,'close') as close_preview, patch.object(W.QMessageBox,'warning') as warning:
    window.refresh_preview()
    close_preview.assert_not_called()
    warning.assert_called_once()
with patch('viewer.APP_VERSION','0.2.0'), patch.object(C.QProcess,'startDetached') as restart:
    window.refresh_preview()
    restart.assert_not_called()
with patch('viewer.APP_VERSION','0.2.0-dev'), patch.object(C.QProcess,'startDetached') as restart, patch.object(W.QMessageBox,'information') as info:
    tab.busy=True
    window.refresh_preview()
    restart.assert_not_called()
    info.assert_called_once()
    tab.busy=False
print('PASS: dev refresh restarts safely, handles launch failure, and respects stable/busy guards')
for maximized in (False,True):
    original=W.QMainWindow()
    original.setGeometry(40,50,500,400)
    if maximized:
        original.showMaximized()
    else:
        original.show()
    app.processEvents()
    encoded=bytes(original.saveGeometry().toBase64()).decode('ascii')
    restored=W.QMainWindow()
    with patch('viewer.APP_VERSION','0.2.0-dev'):
        show_preview_window(restored,encoded)
    app.processEvents()
    assert restored.isMaximized()==maximized
    if not maximized:
        assert restored.size()==original.size()
        assert restored.pos()==original.pos()
    original.close()
    restored.close()
print('PASS: refresh restores normal window geometry and maximized state')
with patch('viewer.APP_VERSION','0.2.0-dev'), tempfile.TemporaryDirectory(prefix='wsi_preview_sample_') as folder:
    folder=Path(folder)
    study='1ebbf9f3-d427-28d0-d08e-acb971b99668_144927'
    for suffix in ('.svs.png','.svs_mask.png','.csv'):
        (folder/(study+suffix)).touch()
    saved_paths=tab.paths
    tab.paths={}
    with patch('viewer.resource_path',return_value=folder), patch.object(tab,'load_study') as load_sample:
        window.load_preview_sample()
        load_sample.assert_called_once_with({'base':str(folder/(study+'.svs.png')),'mask':str(folder/(study+'.svs_mask.png')),'csv':str(folder/(study+'.csv'))})
    with patch('viewer.APP_VERSION','0.2.0'), patch.object(tab,'load_study') as load_sample:
        window.load_preview_sample()
        load_sample.assert_not_called()
    with patch('viewer.sys.frozen',True,create=True), patch.object(tab,'load_study') as load_sample:
        window.load_preview_sample()
        load_sample.assert_not_called()
    (folder/(study+'.csv')).unlink()
    with patch('viewer.resource_path',return_value=folder), patch.object(tab,'load_study') as load_sample:
        window.load_preview_sample()
        load_sample.assert_not_called()
        assert 'unavailable' in tab.status.text()
    tab.paths=saved_paths
print('PASS: dev sample autoload selects matching inputs, handles missing files, and excludes stable/frozen builds')
window.close()
print('PASS: GUI creation, independent thresholds, overlay shortcut, independent tabs, typing guard')
