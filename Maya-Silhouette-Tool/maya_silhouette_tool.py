"""Maya 2027 silhouette isolate tool. Run to open GUI; hotkey: silhouette_toggle()."""
import maya.cmds as cmds
import __main__

KEY = '_maya_silhouette_tool_state_v1'
WIN = 'mayaSilhouetteToolWindow'

def state():
    if not hasattr(__main__, KEY):
        setattr(__main__, KEY, {
            'active': False, 'targets': [], 'mode': 'Include',
            'controller_colour': (0.0, 0.0, 1.0), 'silhouette_darkness': 10,
            'background_brightness': 245
        })
    return getattr(__main__, KEY)

def panel():
    p = cmds.getPanel(withFocus=True)
    if p and cmds.getPanel(typeOf=p) == 'modelPanel': return p
    p = cmds.getPanel(underPointer=True)
    if p and cmds.getPanel(typeOf=p) == 'modelPanel': return p
    return next((x for x in (cmds.getPanel(visiblePanels=True) or [])
                 if cmds.getPanel(typeOf=x) == 'modelPanel'), None)

def valid_targets():
    s = state()
    s['targets'] = [x for x in s['targets'] if cmds.objExists(x)]
    return s['targets']

def refresh_list(*_):
    if not cmds.textScrollList('silIsoList', exists=True): return
    cmds.textScrollList('silIsoList', edit=True, removeAll=True)
    targets = valid_targets()
    if targets: cmds.textScrollList('silIsoList', edit=True, append=targets)
    cmds.text('silIsoStatus', edit=True, label='Silhouette: ' + ('ON' if state()['active'] else 'OFF'))

def set_mode(*_):
    if state()['active']:
        cmds.warning('Turn silhouette OFF before changing isolation mode.')
        cmds.optionMenu('silIsoMode', edit=True, value=state().get('mode', 'Include'))
        return
    state()['mode'] = cmds.optionMenu('silIsoMode', query=True, value=True)

def add_selected(*_):
    if state()['active']:
        cmds.warning('Turn silhouette OFF before changing the isolation list.'); return
    selected = cmds.ls(selection=True, long=True, type='transform') or []
    for obj in selected:
        if obj not in state()['targets']: state()['targets'].append(obj)
    refresh_list()

def remove_selected(*_):
    if state()['active']:
        cmds.warning('Turn silhouette OFF before changing the isolation list.'); return
    selected = cmds.textScrollList('silIsoList', query=True, selectItem=True) or []
    state()['targets'] = [x for x in state()['targets'] if x not in selected]
    refresh_list()

def clear_list(*_):
    if state()['active']:
        cmds.warning('Turn silhouette OFF before changing the isolation list.'); return
    state()['targets'] = []
    refresh_list()

def apply_controller_colour(rgb):
    """Apply the chosen RGB colour to controller curves while silhouette is active."""
    s = state()
    s['controller_colour'] = tuple(max(0.0, min(1.0, float(v))) for v in rgb)
    if not s.get('active'):
        return
    r, g, b = s['controller_colour']
    for shape in s.get('curves', {}):
        if not cmds.objExists(shape):
            continue
        try:
            cmds.setAttr(shape + '.overrideEnabled', 1)
            cmds.setAttr(shape + '.overrideDisplayType', 0)
            cmds.setAttr(shape + '.overrideRGBColors', 1)
            cmds.setAttr(shape + '.overrideColorR', r)
            cmds.setAttr(shape + '.overrideColorG', g)
            cmds.setAttr(shape + '.overrideColorB', b)
            cmds.setAttr(shape + '.lineWidth', 3)
        except RuntimeError:
            pass
    cmds.refresh(force=True)


def apply_silhouette_darkness(value):
    """Set the silhouette shader to a neutral grey from black (0) to white (255)."""
    s = state()
    value = max(0, min(255, int(value)))
    s['silhouette_darkness'] = value
    if s.get('active') and s.get('shader') and cmds.objExists(s['shader']):
        level = value / 255.0
        cmds.setAttr(s['shader'] + '.outColor', level, level, level, type='double3')
        cmds.refresh(force=True)


def apply_background_brightness(value):
    """Adjust background greyscale, restoring captured values on toggle OFF."""
    s = state()
    value = max(0, min(255, int(value)))
    s['background_brightness'] = value
    if not s.get('active'):
        return
    level = value / 255.0
    for name in s.get('background', {}):
        try:
            cmds.displayRGBColor(name, level, level, level)
        except RuntimeError:
            pass
    cmds.refresh(force=True)

def background_brightness_changed(*_):
    if cmds.intSliderGrp('silIsoBackground', exists=True):
        apply_background_brightness(cmds.intSliderGrp(
            'silIsoBackground', query=True, value=True))

def controller_colour_changed(*_):
    if cmds.colorSliderGrp('silIsoControllerColour', exists=True):
        apply_controller_colour(cmds.colorSliderGrp(
            'silIsoControllerColour', query=True, rgb=True))


def silhouette_darkness_changed(value=None, *_):
    if value is None or not isinstance(value, (int, float)):
        value = cmds.intSliderGrp('silIsoDarkness', query=True, value=True)
    apply_silhouette_darkness(value)


def restore():
    s = state()
    if not s['active']: return
    # Restore the viewport's prior Isolate Select state and members.
    p = s.get('panel')
    if p and cmds.modelPanel(p, exists=True) and s.get('isolate_changed'):
        try:
            cmds.isolateSelect(p, state=False)
            if s.get('isolate_previous'):
                cmds.isolateSelect(p, state=True)
                for obj in s.get('isolate_members', []):
                    if cmds.objExists(obj):
                        cmds.isolateSelect(p, addDagObject=obj)
        except RuntimeError as exc:
            cmds.warning('Could not fully restore Isolate Select: %s' % exc)
    for sg, members in s.get('memberships', {}).items():
        if not cmds.objExists(sg): continue
        for member in members:
            try:
                if cmds.objExists(member.split('.')[0]):
                    cmds.sets(member, edit=True, forceElement=sg)
            except RuntimeError: pass
    for node in (s.get('sg'), s.get('shader')):
        if node and cmds.objExists(node):
            try: cmds.delete(node)
            except RuntimeError: pass
    for shape, attrs in s.get('curves', {}).items():
        if not cmds.objExists(shape): continue
        for attr, value in attrs.items():
            try: cmds.setAttr(shape + '.' + attr, value)
            except (RuntimeError, ValueError, TypeError): pass
    p = s.get('panel')
    if p and cmds.modelPanel(p, exists=True):
        ed = cmds.modelPanel(p, query=True, modelEditor=True)
        for flag, val in s.get('editor', {}).items():
            try: cmds.modelEditor(ed, edit=True, **{flag: val})
            except (RuntimeError, TypeError): pass
    for name, rgb in s.get('background', {}).items():
        try: cmds.displayRGBColor(name, *rgb)
        except RuntimeError: pass
    for flag, val in s.get('manip', {}).items():
        try:
            if isinstance(val, (list, tuple)): val = val[0]
            cmds.manipOptions(**{flag: float(val)})
        except (RuntimeError, TypeError, ValueError, IndexError): pass
    s['active'] = False
    for key in ('isolate_changed', 'isolate_previous', 'isolate_members', 'memberships', 'curves', 'editor', 'background', 'manip', 'sg', 'shader', 'panel'):
        s.pop(key, None)
    cmds.refresh(force=True)
    refresh_list()
    print('Silhouette OFF: original scene and viewport settings restored.')

def silhouette_toggle(*_):
    s = state()
    if s['active']:
        restore(); return
    p = panel()
    if not p:
        cmds.warning('No active model viewport.'); return
    ed = cmds.modelPanel(p, query=True, modelEditor=True)
    targets = valid_targets()
    # If list empty, preserve normal behaviour: silhouette entire scene.
    all_shapes = [x for x in (cmds.ls(type='mesh', long=True) or [])
                  if not cmds.getAttr(x + '.intermediateObject')]
    if not all_shapes:
        cmds.warning('No mesh geometry found.'); return
    def in_target(shape):
        return any(shape.startswith(t + '|') for t in targets)
    exclude = s.get('mode', 'Include') == 'Exclude'
    visible_shapes = [x for x in all_shapes
                      if not targets or (not in_target(x) if exclude else in_target(x))]
    if not visible_shapes:
        cmds.warning('No meshes remain after applying the isolation list.'); return
    # Save existing viewport isolation, including its current membership.
    previous_isolate = bool(cmds.isolateSelect(p, query=True, state=True))
    previous_members = []
    if previous_isolate:
        iso_set = cmds.isolateSelect(p, query=True, viewObjects=True)
        if iso_set and cmds.objExists(iso_set):
            previous_members = cmds.sets(iso_set, query=True) or []
    memberships = {}
    for shape in visible_shapes:
        for sg in (cmds.listConnections(shape, type='shadingEngine') or []):
            if sg not in memberships:
                memberships[sg] = cmds.sets(sg, query=True) or []
    flags = ('nurbsCurves', 'displayAppearance', 'displayTextures', 'useDefaultMaterial',
             'wireframeOnShaded', 'grid', 'hud', 'selectionHiliteDisplay', 'shadows',
             'xray', 'displayLights', 'lights', 'cameras', 'imagePlane', 'dimensions')
    editor = {}
    for flag in flags:
        try: editor[flag] = cmds.modelEditor(ed, query=True, **{flag: True})
        except RuntimeError: pass
    background = {}
    for name in ('background', 'backgroundTop', 'backgroundBottom'):
        try: background[name] = cmds.displayRGBColor(name, query=True)
        except RuntimeError: pass
    manip = {}
    for flag in ('scale', 'handleSize', 'lineSize', 'linePick'):
        try: manip[flag] = cmds.manipOptions(query=True, **{flag: True})
        except RuntimeError: pass
    curves = {}
    attrs = ('overrideEnabled', 'overrideRGBColors', 'overrideColorR',
             'overrideColorG', 'overrideColorB', 'overrideDisplayType', 'lineWidth')
    for shape in (cmds.ls(type='nurbsCurve', long=True) or []):
        if targets and (in_target(shape) if exclude else not in_target(shape)): continue
        try: curves[shape] = {a: cmds.getAttr(shape + '.' + a) for a in attrs}
        except RuntimeError: pass
    shader = cmds.shadingNode('surfaceShader', asShader=True, name='silIsoTempShader#')
    sg = cmds.sets(renderable=True, noSurfaceShader=True, empty=True, name='silIsoTempSG#')
    cmds.connectAttr(shader + '.outColor', sg + '.surfaceShader', force=True)
    darkness = max(0, min(255, int(s.get('silhouette_darkness', 10))))
    level = darkness / 255.0
    cmds.setAttr(shader + '.outColor', level, level, level, type='double3')
    s.update(active=True, isolate_changed=False,
             isolate_previous=previous_isolate, isolate_members=previous_members,
             memberships=memberships,
             editor=editor, background=background, manip=manip, curves=curves,
             panel=p, shader=shader, sg=sg)
    try:
        if targets:
            # Isolate Select is panel-local and does not touch rig visibility plugs.
            cmds.isolateSelect(p, state=False)
            s['isolate_changed'] = True
            cmds.isolateSelect(p, state=True)
            if exclude:
                # Isolate all remaining mesh and NURBS-curve transforms.
                # Excluded branches never enter the panel's isolate set.
                kept_shapes = visible_shapes + list(curves)
                keep_parents = set()
                for shape in kept_shapes:
                    parents = cmds.listRelatives(shape, parent=True, fullPath=True) or []
                    if parents:
                        keep_parents.add(parents[0])
                for obj in sorted(keep_parents):
                    cmds.isolateSelect(p, addDagObject=obj)
            else:
                for obj in targets:
                    cmds.isolateSelect(p, addDagObject=obj)
        for shape in visible_shapes: cmds.sets(shape, edit=True, forceElement=sg)
        cmds.modelEditor(ed, edit=True, displayAppearance='smoothShaded',
                         displayTextures=False, useDefaultMaterial=False,
                         wireframeOnShaded=False, grid=False, hud=False,
                         selectionHiliteDisplay=True, nurbsCurves=True, shadows=False,
                         xray=False, displayLights='default', lights=False,
                         cameras=False, imagePlane=False, dimensions=False)
        for shape in curves:
            try:
                r, g, b = s.get('controller_colour', (0.0, 0.0, 1.0))
                for a, v in (('overrideEnabled', 1), ('overrideDisplayType', 0),
                             ('overrideRGBColors', 1), ('overrideColorR', r),
                             ('overrideColorG', g), ('overrideColorB', b), ('lineWidth', 3)):
                    cmds.setAttr(shape + '.' + a, v)
            except RuntimeError: pass
        for name in background:
            cmds.displayRGBColor(name, *([s.get('background_brightness', 245) / 255.0] * 3))
        cmds.manipOptions(scale=3.0, handleSize=40.0, lineSize=3.0, linePick=3.0)
        cmds.refresh(force=True)
        refresh_list()
        print('Silhouette ON: %d meshes; viewport Isolate Select %s.' % (len(visible_shapes), 'enabled' if targets else 'unchanged'))
    except Exception:
        restore()
        raise

def show_silhouette_gui():
    if cmds.window(WIN, exists=True): cmds.deleteUI(WIN)
    cmds.window(WIN, title='Maya Silhouette Tool', sizeable=True, widthHeight=(480, 510))
    cmds.columnLayout(adjustableColumn=True, rowSpacing=7)
    cmds.text(label='Choose whether listed objects are kept or excluded.', align='left')
    cmds.optionMenu('silIsoMode', label='List behaviour', changeCommand=set_mode)
    cmds.menuItem(label='Include')
    cmds.menuItem(label='Exclude')
    cmds.optionMenu('silIsoMode', edit=True, value=state().get('mode', 'Include'))
    cmds.text(label='Empty list = silhouette all meshes (no isolation).', align='left')
    cmds.colorSliderGrp('silIsoControllerColour', label='Controller Colour',
                        rgb=state().get('controller_colour', (0.0, 0.0, 1.0)),
                        changeCommand=controller_colour_changed)
    cmds.intSliderGrp('silIsoDarkness', label='Silhouette Darkness',
                      field=True, minValue=0, maxValue=255,
                      value=state().get('silhouette_darkness', 10),
                      changeCommand=silhouette_darkness_changed,
                      dragCommand=silhouette_darkness_changed)
    cmds.intSliderGrp('silIsoBackground', label='Background Brightness',
                      field=True, minValue=0, maxValue=255,
                      value=state().get('background_brightness', 245),
                      changeCommand=background_brightness_changed,
                      dragCommand=background_brightness_changed)
    cmds.textScrollList('silIsoList', allowMultiSelection=True, height=185)
    cmds.rowLayout(numberOfColumns=3, adjustableColumn=1)
    cmds.button(label='Add Selected', command=add_selected)
    cmds.button(label='Remove Selected', command=remove_selected)
    cmds.button(label='Clear List', command=clear_list)
    cmds.setParent('..')
    cmds.button(label='Toggle Silhouette ON / OFF', height=36, command=silhouette_toggle)
    cmds.text('silIsoStatus', label='Silhouette: OFF')
    cmds.text(label='Hotkey: import maya_silhouette_tool as si; si.silhouette_toggle()', align='left')
    cmds.showWindow(WIN)
    refresh_list()

# Keep these callable after executing in Script Editor / shelf.
__main__.silhouette_toggle = silhouette_toggle
__main__.show_silhouette_gui = show_silhouette_gui
if __name__ == '__main__':
    show_silhouette_gui()
