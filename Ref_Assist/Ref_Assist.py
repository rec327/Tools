"""Ref Assist - reference tools for Maya."""
import maya.cmds as cmds

WINDOW = "Ref_Assist_Window"
MARKER = "imagePlaneFrameOffsetNode"
SOURCE_ATTR = "ipoOriginalSource"
LAST_ATTR = "ipoLastOffset"
PRE_FREEZE_ATTR = "ipoPreFreezeOffset"
FROZEN_ATTR = "ipoFreezeActive"
FREEZE_FRAME_ATTR = "ipoFreezeFrame"
SIZE_W_ATTR = "ipoOriginalWidth"
SIZE_H_ATTR = "ipoOriginalHeight"

NUDGE_LAST = 0
MATCH_SOURCE = None
MATCH_TARGET = None
BUTTON_WIDTH = 130


def planes():
    result = []
    for node in cmds.ls(selection=True, long=True) or []:
        try:
            node_type = cmds.nodeType(node)
        except RuntimeError:
            continue
        if node_type == "imagePlane":
            result.append(node)
        elif node_type == "transform":
            result.extend(cmds.listRelatives(
                node, shapes=True, fullPath=True, type="imagePlane") or [])
    return list(dict.fromkeys(result))


def required_planes():
    result = planes()
    if not result:
        cmds.warning("Select one or more image planes.")
    return result


def add_attr(node, name, attr_type=None, data_type=None, value=None):
    if not cmds.attributeQuery(name, node=node, exists=True):
        args = {"longName": name}
        if data_type:
            args["dataType"] = data_type
        else:
            args["attributeType"] = attr_type
        cmds.addAttr(node, **args)
        if value is not None:
            if data_type == "string":
                cmds.setAttr(node + "." + name, value, type="string")
            else:
                cmds.setAttr(node + "." + name, value)


def notice(text):
    try:
        cmds.inViewMessage(amg=text, pos="topCenter", fade=True)
    except RuntimeError:
        pass


def offset_node(plane):
    incoming = cmds.listConnections(
        plane + ".frameExtension", source=True, destination=False, plugs=True) or []
    for plug in incoming:
        node = plug.split(".", 1)[0]
        if (cmds.nodeType(node) == "plusMinusAverage" and
                cmds.attributeQuery(MARKER, node=node, exists=True)):
            return node
    return None


def create_offset_node(plane):
    found = offset_node(plane)
    if found:
        return found
    frame_plug = plane + ".frameExtension"
    incoming = cmds.listConnections(
        frame_plug, source=True, destination=False, plugs=True) or []
    if not incoming:
        cmds.warning("Enable Use Image Sequence on {} first.".format(plane))
        return None
    source = incoming[0]
    name = plane.split("|")[-1].replace(":", "_") + "_FrameOffset#"
    node = cmds.createNode("plusMinusAverage", name=name)
    add_attr(node, MARKER, "bool", value=True)
    add_attr(node, SOURCE_ATTR, data_type="string", value=source)
    add_attr(node, LAST_ATTR, "double", value=0.0)
    add_attr(node, PRE_FREEZE_ATTR, "double", value=0.0)
    add_attr(node, FROZEN_ATTR, "bool", value=False)
    add_attr(node, FREEZE_FRAME_ATTR, "double", value=1.0)
    cmds.setAttr(node + ".operation", 1)
    cmds.connectAttr(source, node + ".input1D[0]", force=True)
    cmds.setAttr(node + ".input1D[1]", 0)
    cmds.connectAttr(node + ".output1D", frame_plug, force=True)
    return node


def get_node(plane):
    return offset_node(plane) or create_offset_node(plane)


def frozen(node):
    return bool(cmds.getAttr(node + "." + FROZEN_ATTR))


def current_offset():
    selected = planes()
    if not selected:
        return 0
    node = offset_node(selected[0])
    if not node:
        return 0
    return cmds.getAttr(node + ".input1D[1]")


def set_total(value):
    selected = required_planes()
    if not selected:
        return
    value = int(round(value))
    cmds.undoInfo(openChunk=True, chunkName="Set Image Plane Offset")
    try:
        for plane in selected:
            node = get_node(plane)
            if not node or frozen(node):
                continue
            cmds.setAttr(node + ".input1D[1]", value)
    finally:
        cmds.undoInfo(closeChunk=True)
    update_ui()


def add_offset(delta):
    selected = required_planes()
    if not selected:
        return
    for plane in selected:
        node = get_node(plane)
        if node and not frozen(node):
            value = cmds.getAttr(node + ".input1D[1]") + delta
            cmds.setAttr(node + ".input1D[1]", int(round(value)))


def nudge_drag(value):
    global NUDGE_LAST
    value = int(round(value))
    delta = value - NUDGE_LAST
    if delta:
        add_offset(delta)
    NUDGE_LAST = value
    update_offset_field()


def nudge_change(value):
    global NUDGE_LAST
    value = int(round(value))
    delta = value - NUDGE_LAST
    if delta:
        add_offset(delta)
    NUDGE_LAST = 0
    cmds.intSliderGrp("ipo_nudge", edit=True, value=0)
    update_ui()


def reset_nudge(*_):
    global NUDGE_LAST
    NUDGE_LAST = 0
    if cmds.intSliderGrp("ipo_nudge", exists=True):
        cmds.intSliderGrp("ipo_nudge", edit=True, value=0)


def zero_total(*_):
    """Clear the active frame offset without changing the remembered value."""
    selected = required_planes()
    if not selected:
        return
    cleared = 0
    frozen_planes = []
    cmds.undoInfo(openChunk=True, chunkName="Zero Total Image Plane Offset")
    try:
        for plane in selected:
            node = get_node(plane)
            if not node:
                continue
            if frozen(node):
                frozen_planes.append(plane.split("|")[-1])
                continue
            try:
                cmds.setAttr(node + ".input1D[1]", 0)
                cleared += 1
            except RuntimeError as error:
                cmds.warning("Could not zero offset on {}: {}".format(plane, error))
    finally:
        cmds.undoInfo(closeChunk=True)
    update_offset_field()
    if frozen_planes:
        cmds.warning("Unfreeze these image planes before zeroing their offsets: {}".format(", ".join(frozen_planes)))
    if cleared:
        notice("Total frame offset set to <hl>zero</hl> (remembered offset preserved)")


def total_changed(value):
    set_total(value)
    reset_nudge()


def remember_offset(*_):
    for plane in required_planes():
        node = get_node(plane)
        if node and not frozen(node):
            cmds.setAttr(node + "." + LAST_ATTR,
                         cmds.getAttr(node + ".input1D[1]"))
    notice("Offset <hl>remembered</hl>")


def restore_offset(*_):
    for plane in required_planes():
        node = get_node(plane)
        if node and not frozen(node):
            cmds.setAttr(node + ".input1D[1]",
                         int(round(cmds.getAttr(node + "." + LAST_ATTR))))
    update_ui()


def frame_at(plane, time_value):
    old = cmds.currentTime(query=True)
    try:
        cmds.currentTime(time_value, edit=True, update=False)
        return cmds.getAttr(plane + ".frameExtension")
    finally:
        cmds.currentTime(old, edit=True, update=False)


def align_at(timeline_frame):
    """
    Align sequence frame 1 to the specified timeline frame using the
    original image-sequence source, ignoring any existing offset.
    """

    for plane in required_planes():

        node = get_node(plane)

        if not node or frozen(node):
            continue

        source_plug = cmds.getAttr(node + "." + SOURCE_ATTR)

        if not source_plug:
            cmds.warning(
                "Could not determine original frame source for {}".format(
                    plane
                )
            )
            continue

        old_time = cmds.currentTime(query=True)

        try:
            cmds.currentTime(
                timeline_frame,
                edit=True,
                update=True
            )

            cmds.refresh(force=True)

            source_frame = cmds.getAttr(source_plug)

        finally:
            cmds.currentTime(
                old_time,
                edit=True,
                update=True
            )

        required_offset = int(round(1.0 - source_frame))

        cmds.setAttr(
            node + ".input1D[1]",
            required_offset
        )

def start_current(*_):
    align_at(cmds.currentTime(query=True))
    notice("Sequence frame 1 aligned to the <hl>current frame</hl>")


def bookmarks():
    result = []
    for node in cmds.ls(type="timeSliderBookmark") or []:
        try:
            result.append((cmds.getAttr(node + ".name"),
                           cmds.getAttr(node + ".timeRangeStart"),
                           cmds.getAttr(node + ".timeRangeStop")))
        except RuntimeError:
            pass
    return result


def bookmark_label(item):
    return "{}  ({} - {})".format(*item)


def populate_bookmarks(*_):
    """Rebuild the bookmark menu from the current scene's Time Slider bookmarks."""
    menu = "ipo_bookmarks"
    if not cmds.optionMenu(menu, exists=True):
        return

    items = bookmarks()

    # Remove the old menu entries before rebuilding the menu.
    cmds.optionMenu(menu, edit=True, deleteAllItems=True)

    if not items:
        cmds.menuItem(parent=menu, label="No Time Slider Bookmarks")
        cmds.optionMenu(menu, edit=True, value="No Time Slider Bookmarks")
        return

    labels = []
    for item in items:
        label = bookmark_label(item)
        cmds.menuItem(parent=menu, label=label)
        labels.append(label)

    # Explicitly select a valid entry after rebuilding. Maya can otherwise
    # leave an optionMenu with no current value after deleteAllItems.
    cmds.optionMenu(menu, edit=True, value=labels[0])


def align_bookmark(*_):
    """Align sequence frame 1 to the selected bookmark start."""

    selected_label = cmds.optionMenu(
        "ipo_bookmarks",
        query=True,
        value=True
    )

    selected_bookmark = None

    for item in bookmarks():
        if bookmark_label(item) == selected_label:
            selected_bookmark = item
            break

    if selected_bookmark is None:
        cmds.warning("Select a valid Time Slider Bookmark.")
        return

    cmds.undoInfo(
        openChunk=True,
        chunkName="Align To Bookmark"
    )

    try:
        align_at(selected_bookmark[1])

    finally:
        cmds.undoInfo(closeChunk=True)

    notice(
        "Sequence frame 1 aligned to <hl>bookmark start</hl>"
    )


def freeze_frame(*_):
    selected = required_planes()
    if not selected:
        return
    mode = cmds.radioButtonGrp("ipo_freezeMode", query=True, select=True)
    for plane in selected:
        node = get_node(plane)
        if not node or frozen(node):
            continue
        value = (frame_at(plane, cmds.currentTime(query=True)) if mode == 1 else
                 cmds.floatFieldGrp("ipo_freezeValue", query=True, value1=True))
        add_attr(node, PRE_FREEZE_ATTR, "double", value=0.0)
        cmds.setAttr(node + "." + PRE_FREEZE_ATTR,
                     cmds.getAttr(node + ".input1D[1]"))
        input_plug = node + ".input1D[0]"
        source = cmds.listConnections(
            input_plug, source=True, destination=False, plugs=True) or []
        if source:
            cmds.setAttr(node + "." + SOURCE_ATTR, source[0], type="string")
            cmds.disconnectAttr(source[0], input_plug)
        cmds.setAttr(input_plug, value)
        cmds.setAttr(node + ".input1D[1]", 0)
        cmds.setAttr(node + "." + FREEZE_FRAME_ATTR, value)
        cmds.setAttr(node + "." + FROZEN_ATTR, True)
    update_ui()


def unfreeze_frame(*_):
    for plane in required_planes():
        node = offset_node(plane)
        if not node or not frozen(node):
            continue
        source = cmds.getAttr(node + "." + SOURCE_ATTR)
        if source and cmds.objExists(source):
            cmds.connectAttr(source, node + ".input1D[0]", force=True)
        restore_attr = PRE_FREEZE_ATTR if cmds.attributeQuery(
            PRE_FREEZE_ATTR, node=node, exists=True) else LAST_ATTR
        cmds.setAttr(node + ".input1D[1]",
                     int(round(cmds.getAttr(node + "." + restore_attr))))
        cmds.setAttr(node + "." + FROZEN_ATTR, False)
    update_ui()


def camera_locked(plane):
    plug = plane + ".lockedToCamera"
    return bool(cmds.getAttr(plug)) if cmds.objExists(plug) else False


def position_plug(plane, axis):
    """Camera planes use image-plane offsets; world planes use transform translation."""
    if camera_locked(plane):
        return plane + "." + {"X": "offsetX", "Y": "offsetY", "Z": "depth"}[axis]
    parents = cmds.listRelatives(plane, parent=True, fullPath=True) or []
    if not parents or cmds.nodeType(parents[0]) != "transform":
        raise RuntimeError("No transform found for world-space image plane: {}".format(plane))
    return parents[0] + ".translate" + axis


def position_value(axis):
    selected = planes()
    if not selected:
        return 0.0
    return cmds.getAttr(position_plug(selected[0], axis))


def set_position(axis, value, update=True):
    for plane in required_planes():
        plug = position_plug(plane, axis)
        try:
            cmds.setAttr(plug, float(value))
        except RuntimeError as error:
            cmds.warning("Could not set {}: {}".format(plug, error))
    cmds.refresh(force=True)
    if update:
        update_position_ui()


# Relative, self-centring position sliders. Fields retain absolute coordinates.
POSITION_SLIDER_LAST = {"X": 0.0, "Y": 0.0, "Z": 0.0}

def position_slider(axis, value):
    global POSITION_SLIDER_LAST
    value = float(value)
    delta = value - POSITION_SLIDER_LAST[axis]
    POSITION_SLIDER_LAST[axis] = value
    selected = planes()
    if not selected or not delta:
        return
    for plane in selected:
        # Camera offsets need finer control than world-space translation.
        sensitivity = 0.020 if camera_locked(plane) and axis != "Z" else (0.20 if camera_locked(plane) else 0.5)
        plug = position_plug(plane, axis)
        try:
            cmds.setAttr(plug, cmds.getAttr(plug) + delta * sensitivity)
        except RuntimeError as error:
            cmds.warning("Could not set {}: {}".format(plug, error))
    cmds.refresh(force=True)
    if cmds.floatFieldGrp("ipo_pos" + axis, exists=True):
        cmds.floatFieldGrp("ipo_pos" + axis, edit=True, value1=position_value(axis))

def position_slider_release(axis, value):
    position_slider(axis, value)
    POSITION_SLIDER_LAST[axis] = 0.0
    cmds.floatSlider("ipo_pos" + axis + "Slider", edit=True, value=0.0)

def position_field(axis, value):
    set_position(axis, float(value), False)
    POSITION_SLIDER_LAST[axis] = 0.0
    cmds.floatSlider("ipo_pos" + axis + "Slider", edit=True, value=0.0)


def reset_position(*_):
    selected = required_planes()
    if not selected:
        return
    cmds.undoInfo(openChunk=True, chunkName="Reset Image Plane Position")
    try:
        for plane in selected:
            for axis in ("X", "Y", "Z"):
                try:
                    cmds.setAttr(position_plug(plane, axis),
                                 100 if camera_locked(plane) and axis == "Z" else 0)
                except RuntimeError as error:
                    cmds.warning("Could not reset {}: {}".format(plane, error))
    finally:
        cmds.undoInfo(closeChunk=True)
    update_position_ui()


def capture_size_baseline(plane, width=None, height=None):
    add_attr(plane, SIZE_W_ATTR, "double")
    add_attr(plane, SIZE_H_ATTR, "double")
    width = cmds.getAttr(plane + ".width") if width is None else width
    height = cmds.getAttr(plane + ".height") if height is None else height
    cmds.setAttr(plane + "." + SIZE_W_ATTR, width)
    cmds.setAttr(plane + "." + SIZE_H_ATTR, height)


def expand_size_slider_range(value):
    """Expand the soft range gradually, up to the 10,000 percent limit."""
    control = "ipo_size"
    if not cmds.floatSliderGrp(control, exists=True):
        return

    value = max(0.001, min(10000.0, float(value)))
    current_max = cmds.floatSliderGrp(control, query=True, maxValue=True)

    # Expand only when close to the end. Add 25 percent rather than doubling,
    # which keeps the control responsive without jumping to huge values.
    if value >= current_max * 0.90 and current_max < 10000.0:
        new_max = min(10000.0, max(current_max * 1.25, value * 1.10))
        cmds.floatSliderGrp(control, edit=True, maxValue=new_max)


def size_changed(value):
    value = max(0.001, min(10000.0, float(value)))
    expand_size_slider_range(value)

    for plane in required_planes():
        if not cmds.attributeQuery(SIZE_W_ATTR, node=plane, exists=True):
            capture_size_baseline(plane)
        scale = value / 100.0
        cmds.setAttr(plane + ".width",
                     cmds.getAttr(plane + "." + SIZE_W_ATTR) * scale)
        cmds.setAttr(plane + ".height",
                     cmds.getAttr(plane + "." + SIZE_H_ATTR) * scale)
    cmds.refresh(force=True)


def adjust_size_percent(delta, *_):
    """Add a fixed percentage-point adjustment to the current size value."""
    control = "ipo_size"
    if not cmds.floatSliderGrp(control, exists=True):
        return

    current = cmds.floatSliderGrp(control, query=True, value=True)
    new_value = max(0.001, min(10000.0, current + float(delta)))

    # Let the existing adaptive range provide spare travel near the upper end.
    expand_size_slider_range(new_value)
    cmds.floatSliderGrp(control, edit=True, value=new_value)
    size_changed(new_value)


def size_minus_25(*_):
    adjust_size_percent(-25.0)


def size_minus_10(*_):
    adjust_size_percent(-10.0)


def size_plus_10(*_):
    adjust_size_percent(10.0)


def size_plus_25(*_):
    adjust_size_percent(25.0)


def reset_size(*_):
    for plane in required_planes():
        if cmds.attributeQuery(SIZE_W_ATTR, node=plane, exists=True):
            cmds.setAttr(plane + ".width",
                         cmds.getAttr(plane + "." + SIZE_W_ATTR))
            cmds.setAttr(plane + ".height",
                         cmds.getAttr(plane + "." + SIZE_H_ATTR))
    cmds.floatSliderGrp("ipo_size", edit=True, minValue=0.001, maxValue=200, value=100)


# Matching uses loaded nodes, avoiding unreliable selection-order assumptions.
def short_name(node):
    return node.split("|")[-1] if node else "Not loaded"


def load_source(*_):
    global MATCH_SOURCE
    selected = planes()
    if len(selected) != 1:
        cmds.warning("Select exactly one image plane to load as Source.")
        return
    MATCH_SOURCE = selected[0]
    update_match_ui()


def load_target(*_):
    global MATCH_TARGET
    selected = planes()
    if len(selected) != 1:
        cmds.warning("Select exactly one image plane to load as Target.")
        return
    MATCH_TARGET = selected[0]
    update_match_ui()


def swap_match(*_):
    global MATCH_SOURCE, MATCH_TARGET
    MATCH_SOURCE, MATCH_TARGET = MATCH_TARGET, MATCH_SOURCE
    update_match_ui()


def clear_match(*_):
    global MATCH_SOURCE, MATCH_TARGET
    MATCH_SOURCE = MATCH_TARGET = None
    update_match_ui()


def valid_match():
    global MATCH_SOURCE, MATCH_TARGET
    if MATCH_SOURCE and not cmds.objExists(MATCH_SOURCE):
        MATCH_SOURCE = None
    if MATCH_TARGET and not cmds.objExists(MATCH_TARGET):
        MATCH_TARGET = None
    if not MATCH_SOURCE or not MATCH_TARGET:
        cmds.warning("Load both Source and Target image planes.")
        update_match_ui()
        return None, None
    if MATCH_SOURCE == MATCH_TARGET:
        cmds.warning("Source and Target must be different image planes.")
        return None, None
    return MATCH_SOURCE, MATCH_TARGET


def match_parameters(do_position=True, do_size=True):
    source, target = valid_match()
    if not source:
        return
    cmds.undoInfo(openChunk=True, chunkName="Match Image Planes")
    try:
        if do_position:
            for axis in ("X", "Y", "Z"):
                source_plug = position_plug(source, axis)
                target_plug = position_plug(target, axis)
                cmds.setAttr(target_plug, cmds.getAttr(source_plug))
            if camera_locked(source) != camera_locked(target):
                cmds.warning("Placement modes differ. Values were mapped by axis, but camera offsets and world-space Image Center use different coordinate systems.")
        if do_size:
            width = cmds.getAttr(source + ".width")
            height = cmds.getAttr(source + ".height")
            cmds.setAttr(target + ".width", width)
            cmds.setAttr(target + ".height", height)
            capture_size_baseline(target, width, height)
    finally:
        cmds.undoInfo(closeChunk=True)
    cmds.refresh(force=True)
    notice("Target matched to Source")


def match_position(*_):
    match_parameters(True, False)


def match_size(*_):
    match_parameters(False, True)


def match_both(*_):
    match_parameters(True, True)


def match_image_plane_scale(*_):
    """Copy Size X and Size Y, leaving Width and Height unchanged."""
    source, target = valid_match()
    if not source:
        return
    values = [(axis, cmds.getAttr(source + ".size" + axis)) for axis in ("X", "Y")]
    cmds.undoInfo(openChunk=True, chunkName="Match Image Plane Scale")
    try:
        for axis, value in values:
            cmds.setAttr(target + ".size" + axis, value)
    finally:
        cmds.undoInfo(closeChunk=True)
    cmds.refresh(force=True)
    load_current_scale()
    notice("Target image plane scale matched to Source")

def update_match_ui():
    source = short_name(MATCH_SOURCE) if MATCH_SOURCE and cmds.objExists(MATCH_SOURCE) else "Not loaded"
    target = short_name(MATCH_TARGET) if MATCH_TARGET and cmds.objExists(MATCH_TARGET) else "Not loaded"
    if cmds.text("ipo_sourceLabel", exists=True):
        cmds.text("ipo_sourceLabel", edit=True, label="Source: " + source)
    if cmds.text("ipo_targetLabel", exists=True):
        cmds.text("ipo_targetLabel", edit=True, label="Target: " + target)


def flip_horizontal(*_):
    for plane in required_planes():
        plug = plane + ".flipInX"
        cmds.setAttr(plug, not bool(cmds.getAttr(plug)))
    update_flip_ui()
    load_current_scale()


def rotate_world_image_planes(axis, degrees):
    """Rotate selected world-space image-plane transforms in local axes."""
    selected = required_planes()
    if not selected:
        return
    cmds.undoInfo(openChunk=True, chunkName="Rotate World Image Plane " + axis)
    try:
        for plane in selected:
            if camera_locked(plane):
                cmds.warning("Skipping camera-attached image plane: {}".format(plane))
                continue
            parents = cmds.listRelatives(plane, parent=True, fullPath=True) or []
            if not parents:
                cmds.warning("No transform found for {}".format(plane))
                continue
            amounts = {"X": (degrees, 0, 0), "Y": (0, degrees, 0), "Z": (0, 0, degrees)}[axis]
            try:
                cmds.rotate(*amounts, parents[0], relative=True, objectSpace=True)
            except RuntimeError as error:
                cmds.warning("Could not rotate {}: {}".format(parents[0], error))
    finally:
        cmds.undoInfo(closeChunk=True)
    cmds.refresh(force=True)


def update_flip_ui():
    if not cmds.button("ipo_flip", exists=True):
        return
    selected = planes()
    flipped = bool(selected and cmds.getAttr(selected[0] + ".flipInX"))
    cmds.button("ipo_flip", edit=True,
                label="Unflip Horizontally" if flipped else "Flip Horizontally")


def add_to_reference_display_layer(*_):
    """Create one visible Reference display layer per selected image plane."""
    selected = required_planes()
    if not selected:
        return

    created_layers = []
    processed = set()
    cmds.undoInfo(openChunk=True, chunkName="Add Image Planes to Reference Layers")
    try:
        for plane in selected:
            parents = cmds.listRelatives(plane, parent=True, fullPath=True) or []
            transform = parents[0] if parents else plane
            if transform in processed:
                continue
            processed.add(transform)
            # Use the imported image-plane transform name, not the image-plane shape.
            short = transform.rsplit("|", 1)[-1].replace(":", "_")
            preferred = short + "_LYR"
            try:
                if cmds.objExists(preferred) and cmds.nodeType(preferred) == "displayLayer":
                    layer = preferred
                else:
                    layer = cmds.createDisplayLayer(empty=True,
                        name=(preferred + "#" if cmds.objExists(preferred) else preferred))
                cmds.editDisplayLayerMembers(layer, transform, noRecurse=True)
                cmds.setAttr(layer + ".visibility", 1)  # V: visible
                cmds.setAttr(layer + ".displayType", 2)  # R: Reference
                created_layers.append(layer)
            except RuntimeError as error:
                cmds.warning("Could not add {} to a display layer: {}".format(transform, error))
    finally:
        cmds.undoInfo(closeChunk=True)
    if created_layers:
        notice("Visible Reference layer(s) ready: <hl>{}</hl>".format(", ".join(created_layers)))


def remove_offset(*_):
    for plane in required_planes():
        node = offset_node(plane)
        if not node:
            continue
        frame_plug = plane + ".frameExtension"
        source = cmds.getAttr(node + "." + SOURCE_ATTR)
        if cmds.isConnected(node + ".output1D", frame_plug):
            cmds.disconnectAttr(node + ".output1D", frame_plug)
        if source and cmds.objExists(source):
            cmds.connectAttr(source, frame_plug, force=True)
        cmds.delete(node)
    update_ui()


def update_offset_field():
    if cmds.floatFieldGrp("ipo_total", exists=True):
        cmds.floatFieldGrp("ipo_total", edit=True, value1=current_offset())


def update_position_ui():
    selected = planes()
    locked = bool(selected and camera_locked(selected[0]))
    if cmds.text("ipo_positionMode", exists=True):
        label = ("Camera-locked: X/Y offsets and Depth." if locked else
                 "World-space: Transform Translate X/Y/Z.")
        cmds.text("ipo_positionMode", edit=True, label=label)
    if not selected:
        return
    for axis in ("X", "Y", "Z"):
        value = position_value(axis)
        cmds.floatFieldGrp("ipo_pos" + axis, edit=True, value1=value)
        POSITION_SLIDER_LAST[axis] = 0.0
        cmds.floatSlider("ipo_pos" + axis + "Slider", edit=True, value=0.0)


def update_ui(*_):
    global NUDGE_LAST
    if not cmds.window(WINDOW, exists=True):
        return
    NUDGE_LAST = 0
    update_offset_field()
    cmds.intSliderGrp("ipo_nudge", edit=True, value=0)
    update_position_ui()
    update_match_ui()
    update_flip_ui()
    load_current_scale()




def set_proportional_scale(plane, new_y):
    """Keep the existing X:Y ratio while adjusting image-plane Size Y."""
    old_y = cmds.getAttr(plane + ".sizeY")
    old_x = cmds.getAttr(plane + ".sizeX")
    new_y = max(0.001, float(new_y))
    new_x = old_x * (new_y / old_y) if abs(old_y) > 1e-10 else new_y
    cmds.setAttr(plane + ".sizeX", new_x)
    cmds.setAttr(plane + ".sizeY", new_y)

def scale_changed(value):
    for plane in required_planes():
        try:
            set_proportional_scale(plane, value)
        except RuntimeError as error:
            cmds.warning("Could not scale {}: {}".format(plane, error))
    cmds.refresh(force=True)
    load_current_scale()

def load_current_scale(*_):
    selected = planes()
    if not selected:
        return
    try:
        cmds.floatFieldGrp("ipo_scaleValue", edit=True, value1=cmds.getAttr(selected[0] + ".sizeY"))
    except RuntimeError:
        pass

def reset_scale(*_):
    for plane in required_planes():
        try:
            set_proportional_scale(plane, 1.0)
        except RuntimeError as error:
            cmds.warning("Could not reset scale {}: {}".format(plane, error))
    load_current_scale()

def nudge_scale(delta):
    for plane in required_planes():
        try:
            current = cmds.getAttr(plane + ".sizeY")
            set_proportional_scale(plane, current + delta)
        except RuntimeError as error:
            cmds.warning("Could not scale {}: {}".format(plane, error))
    cmds.refresh(force=True)
    load_current_scale()
def scale_minus_1(*_):
    nudge_scale(-1.0)

def scale_minus_point1(*_):
    nudge_scale(-0.1)

def scale_minus_point01(*_):
    nudge_scale(-0.01)

def scale_plus_point01(*_):
    nudge_scale(0.01)

def scale_plus_point1(*_):
    nudge_scale(0.1)

def scale_plus_1(*_):
    nudge_scale(1.0)


def refresh(*_):
    populate_bookmarks()
    update_ui()


def close(*_):
    if cmds.window(WINDOW, exists=True):
        cmds.deleteUI(WINDOW)


def section(label):
    """Create an independently collapsible section with its own content column."""
    cmds.frameLayout(label=label, collapsable=True,
                     collapse=(label != "SEQUENCE IMPORTER"),
                     marginWidth=6, marginHeight=5)
    cmds.columnLayout(adjustableColumn=True, rowSpacing=5)

def end_section():
    cmds.setParent("..")  # section content column
    cmds.setParent("..")  # frame layout


def position_control(axis, label=None):
    """Native row controls avoid floatSliderGrp label clipping in Maya."""
    cmds.rowLayout(numberOfColumns=2, adjustableColumn=2,
                   columnWidth2=(145, 300), height=32)
    cmds.text(label=axis + " Nudge", align="right", width=140)
    cmds.floatSlider("ipo_pos" + axis + "Slider", minValue=-1.0,
        maxValue=1.0, value=0.0, height=26,
        dragCommand=lambda value, a=axis: position_slider(a, value),
        changeCommand=lambda value, a=axis: position_slider_release(a, value))
    cmds.setParent("..")
    cmds.floatFieldGrp("ipo_pos" + axis, numberOfFields=1,
        label=axis + " Value", precision=4, height=30,
        changeCommand=lambda value, a=axis: position_field(a, value))
    cmds.separator(height=8, style="none")

# VIDEO IMPORT: independent processing, sequence storage and Maya builder.
import os
import re
import json
import shutil
import subprocess
import tempfile
from fractions import Fraction

VIDEO_EXTENSIONS = (".mov", ".mp4", ".m4v", ".avi", ".mkv", ".wmv", ".mpg", ".mpeg", ".webm", ".mts", ".mxf")
VIDEO_NO_CAMERA = "__REF_ASSIST_WORLD_SPACE__"
VIDEO_FRAME_RATE_OPTIONS = ("Source (original)", "23.976", "24", "25", "29.97", "30", "50", "59.94", "60")
DROP_WIDGET = None
DROP_FILTER = None
SELECTED_VIDEO = None

def _qt_modules():
    try:
        from PySide6 import QtCore, QtWidgets
        from shiboken6 import wrapInstance
    except ImportError:
        from PySide2 import QtCore, QtWidgets
        from shiboken2 import wrapInstance
    return QtCore, QtWidgets, wrapInstance

def _binary(name):
    configured = os.environ.get("MAYA_FFMPEG", "").strip('"')
    candidates = []
    if configured:
        candidates.append(configured if name == "ffmpeg" else os.path.join(os.path.dirname(configured), "ffprobe" + (".exe" if os.name == "nt" else "")))
    roots = [os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd(),
             os.path.join(cmds.internalVar(userScriptDir=True), "Ref_Assist")]
    for root in roots:
        for folder in (root, os.path.join(root, "bin"), os.path.join(root, "tools")):
            candidates.append(os.path.join(folder, name + (".exe" if os.name == "nt" else "")))
    candidates += [shutil.which(name), "/opt/homebrew/bin/" + name, "/usr/local/bin/" + name, "/usr/bin/" + name]
    return next((x for x in candidates if x and os.path.isfile(x) and (os.name == "nt" or os.access(x, os.X_OK))), None)

class VideoProcessor:
    @staticmethod
    def inspect(path):
        probe = _binary("ffprobe")
        if not probe:
            raise RuntimeError("FFprobe not found. Install FFmpeg and FFprobe together.")
        result = subprocess.run([probe, "-v", "error", "-select_streams", "v:0", "-show_entries",
                                 "stream=width,height,avg_frame_rate,duration:format=duration", "-of", "json", path],
                                capture_output=True, text=True)
        if result.returncode:
            raise RuntimeError(result.stderr.strip() or "FFprobe failed")
        data = json.loads(result.stdout)
        stream = (data.get("streams") or [{}])[0]
        fps = stream.get("avg_frame_rate", "0/1")
        try:
            fps = round(float(Fraction(fps)), 3)
        except (ValueError, ZeroDivisionError):
            fps = 0
        return {"fps": fps, "width": stream.get("width", 0), "height": stream.get("height", 0),
                "duration": float(stream.get("duration") or data.get("format", {}).get("duration") or 0)}

    @staticmethod
    def convert(path, output_pattern, options, progress=None):
        exe = _binary("ffmpeg")
        if not exe:
            raise RuntimeError("FFmpeg not found. Install FFmpeg or set MAYA_FFMPEG.")
        filters = []
        if options["rate"] != "Source (original)":
            filters.append("fps=" + options["rate"])
        resolution = options["resolution"]
        if resolution != "Original":
            w, h = (1920, 1080) if resolution == "1080p" else (3840, 2160)
            filters.append("scale=w={}:h={}:force_original_aspect_ratio=decrease:force_divisible_by=2".format(w, h))
        fmt = options["format"]
        cmd = [exe, "-hide_banner", "-nostdin", "-y", "-i", path, "-map", "0:v:0", "-an"]
        if filters:
            cmd += ["-vf", ",".join(filters)]
        if fmt == "JPEG":
            cmd += ["-q:v", str(max(2, min(31, round(31 - (options["quality"] / 100.0) * 29))))]
        elif fmt == "EXR":
            cmd += ["-pix_fmt", "gbrpf32le", "-compression", "zip1"]
        cmd += ["-start_number", "1", "-progress", "pipe:1", "-nostats", output_pattern]
        process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        # Use communicate to avoid pipe deadlock; progress shown as indeterminate during conversion.
        out, err = process.communicate()
        if process.returncode:
            raise RuntimeError((err or "Conversion failed")[-1200:])

class SequenceManager:
    @staticmethod
    def destination(path, options):
        if options["location"] == "Project sourceimages":
            root = cmds.workspace(query=True, rootDirectory=True)
            if not root or not os.path.isdir(root):
                raise RuntimeError("Set a valid Maya project or choose Beside video.")
            base = os.path.join(root, "sourceimages", "Ref_Assist")
        else:
            base = os.path.dirname(path)
        stem = re.sub(r"[^A-Za-z0-9_-]+", "_", os.path.splitext(os.path.basename(path))[0]).strip("_") or "reference"
        folder = os.path.join(base, stem)
        i = 2
        while os.path.exists(folder):
            folder = os.path.join(base, "{}_{}".format(stem, i))
            i += 1
        os.makedirs(folder)
        return folder, stem

    @staticmethod
    def convert(path, options):
        folder, stem = SequenceManager.destination(path, options)
        ext = {"JPEG": "jpg", "PNG": "png", "EXR": "exr"}[options["format"]]
        pattern = os.path.join(folder, stem + ".%06d." + ext)
        try:
            VideoProcessor.convert(path, pattern, options)
            frames = sorted(os.path.join(folder, f) for f in os.listdir(folder) if f.lower().endswith("." + ext))
            if not frames:
                raise RuntimeError("No frames were generated.")
            return frames[0], len(frames)
        except Exception:
            shutil.rmtree(folder, ignore_errors=True)
            raise

class MayaImagePlaneBuilder:
    @staticmethod
    def build(first_frame, panel, camera, source, options, info):
        cmds.undoInfo(openChunk=True, chunkName="Ref Assist Import")
        try:
            shape = _create_image_plane_for_sequence(first_frame, panel, camera, source_path=source)
            if not shape:
                raise RuntimeError("Maya image plane creation failed")
            for attr, value in (("refAssistSourceVideo", source),
                                ("refAssistImportSettings", json.dumps({"settings": options, "sourceInfo": info}))):
                if not cmds.attributeQuery(attr, node=shape, exists=True):
                    cmds.addAttr(shape, longName=attr, dataType="string")
                cmds.setAttr(shape + "." + attr, value, type="string")
            return shape
        finally:
            cmds.undoInfo(closeChunk=True)

def update_jpeg_quality_state(*_):
    """Enable JPEG compression control only for JPEG output."""
    if not (cmds.optionMenuGrp("ra_format", exists=True) and
            cmds.intSliderGrp("ra_quality", exists=True)):
        return
    is_jpeg = cmds.optionMenuGrp("ra_format", query=True, value=True) == "JPEG"
    cmds.intSliderGrp("ra_quality", edit=True, enable=is_jpeg)


def _video_options():
    return {"format": cmds.optionMenuGrp("ra_format", query=True, value=True),
            "quality": cmds.intSliderGrp("ra_quality", query=True, value=True),
            "rate": cmds.optionMenuGrp("ipo_videoFrameRate", query=True, value=True),
            "resolution": cmds.optionMenuGrp("ra_resolution", query=True, value=True),
            "location": cmds.optionMenuGrp("ra_location", query=True, value=True)}

def choose_video(path):
    global SELECTED_VIDEO
    path = os.path.abspath(path)
    if not os.path.isfile(path) or os.path.splitext(path)[1].lower() not in VIDEO_EXTENSIONS:
        cmds.warning("Select a supported video file.")
        return
    SELECTED_VIDEO = path
    cmds.text("ra_videoName", edit=True, label=os.path.basename(path))
    try:
        info = VideoProcessor.inspect(path)
        cmds.text("ra_videoInfo", edit=True, label="{} x {} | {} fps | {:.1f} s".format(info["width"], info["height"], info["fps"], info["duration"]))
    except Exception as error:
        cmds.text("ra_videoInfo", edit=True, label="Source inspection unavailable: " + str(error)[:90])

def project_sourceimages_directory():
    """Resolve the active project's sourceImages file rule for file dialogs."""
    try:
        root = cmds.workspace(query=True, rootDirectory=True)
        rule = cmds.workspace(fileRuleEntry="sourceImages") or "sourceimages"
        folder = rule if os.path.isabs(rule) else os.path.join(root, rule)
        folder = os.path.normpath(folder)
        if os.path.isdir(folder):
            return folder
        if root and os.path.isdir(root):
            return root
    except (RuntimeError, OSError):
        pass
    return os.path.expanduser("~")

def browse_video(*_):
    paths = cmds.fileDialog2(fileMode=1, caption="Select Video",
        startingDirectory=project_sourceimages_directory(), fileFilter="Video Files (*.mov *.mp4 *.m4v *.avi *.mkv *.wmv *.mpg *.mpeg *.webm *.mts *.mxf)")
    if paths:
        choose_video(paths[0])

IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".exr", ".tif", ".tiff", ".tga", ".bmp")
SELECTED_SEQUENCE = None

def selected_outliner_camera():
    """Resolve a selected camera shape or transform without relying on selection order."""
    for node in cmds.ls(selection=True, long=True) or []:
        if cmds.nodeType(node) == "camera":
            return _camera_transform(node)
        if cmds.nodeType(node) == "transform":
            if cmds.listRelatives(node, shapes=True, type="camera", fullPath=True):
                return node
    return None

def import_camera(placement, panel, path):
    if placement == "World Space":
        return VIDEO_NO_CAMERA
    if placement == "Selected Camera (Outliner)":
        camera = selected_outliner_camera()
        if not camera:
            raise RuntimeError("Select a camera transform or camera shape in the Outliner first.")
        return camera
    if placement == "New Camera":
        camera = _create_camera_from_current(panel, path)
    else:
        camera = _camera_transform(_camera_for_panel(panel))
    if not camera:
        raise RuntimeError("No valid camera found for the chosen placement.")
    return camera

def inspect_sequence(path):
    """Identify numbered frames beside a selected image; do not copy or convert them."""
    path = os.path.abspath(path)
    if not os.path.isfile(path) or os.path.splitext(path)[1].lower() not in IMAGE_EXTENSIONS:
        raise RuntimeError("Choose an existing supported image sequence frame.")
    match = re.match(r"^(.*?)(\d+)(\.[^.]+)$", os.path.basename(path))
    if not match:
        raise RuntimeError("The filename must end with a frame number, e.g. shot.0001.png.")
    prefix, digits, extension = match.groups()
    files = []
    for name in os.listdir(os.path.dirname(path)):
        m = re.match(r"^" + re.escape(prefix) + r"(\d{" + str(len(digits)) + r"})" + re.escape(extension) + r"$", name, re.I)
        if m:
            files.append((int(m.group(1)), os.path.join(os.path.dirname(path), name)))
    files.sort()
    if not files:
        raise RuntimeError("No numbered sequence frames found.")
    numbers = [n for n, _ in files]
    if len(numbers) != len(set(numbers)) or any(b != a + 1 for a, b in zip(numbers, numbers[1:])):
        raise RuntimeError("Sequence has missing or duplicate frame numbers. Use a contiguous sequence.")
    return files[0][1], len(files), numbers[0]

def browse_sequence(*_):
    global SELECTED_SEQUENCE
    paths = cmds.fileDialog2(fileMode=1, caption="Select Any Numbered Image Sequence Frame",
        startingDirectory=project_sourceimages_directory(), fileFilter="Image Sequences (*.png *.jpg *.jpeg *.exr *.tif *.tiff *.tga *.bmp)")
    if not paths:
        return
    try:
        first, count, start = inspect_sequence(paths[0])
        SELECTED_SEQUENCE = first
        cmds.text("ra_sequenceName", edit=True, label="{} | {} frames | starts {}".format(os.path.basename(first), count, start))
    except Exception as error:
        cmds.warning("Sequence selection failed: {}".format(error))

def import_sequence(*_):
    if not SELECTED_SEQUENCE:
        cmds.warning("Browse for an image sequence first.")
        return
    try:
        first, count, start = inspect_sequence(SELECTED_SEQUENCE)
        panel = _active_model_panel()
        placement = cmds.optionMenuGrp("ra_placement", query=True, value=True)
        camera = import_camera(placement, panel, first)
        cmds.undoInfo(openChunk=True, chunkName="Ref Assist Sequence Import")
        try:
            shape = _create_image_plane_for_sequence(first, panel, camera, source_path=first)
            if not shape:
                raise RuntimeError("Maya did not create the image plane.")
            if start != 1:
                node = get_node(shape)
                if not node:
                    cmds.warning("Could not align the sequence's first frame to timeline frame 1.")
                else:
                    cmds.setAttr(node + ".input1D[1]", start - 1)
            add_attr(shape, "refAssistSequenceSource", data_type="string", value=first)
        finally:
            cmds.undoInfo(closeChunk=True)
        cmds.text("ra_status", edit=True, label="Imported image sequence ({} frames)".format(count))
        update_ui()
        return shape
    except Exception as error:
        cmds.warning("Image sequence import failed: {}".format(error))
        cmds.text("ra_status", edit=True, label="Sequence import failed: {}".format(str(error)[:100]))

def import_video(*_):
    if not SELECTED_VIDEO:
        cmds.warning("Browse or drop a video into Ref Assist first.")
        return
    options = _video_options()
    panel = _active_model_panel()
    placement = cmds.optionMenuGrp("ra_placement", query=True, value=True)
    try:
        camera = import_camera(placement, panel, SELECTED_VIDEO)
    except RuntimeError as error:
        cmds.warning(str(error))
        return
    cmds.progressWindow(title="Ref Assist", progress=0, status="Converting video...", isInterruptable=False)
    try:
        try:
            info = VideoProcessor.inspect(SELECTED_VIDEO)
        except Exception:
            info = {}
        first, count = SequenceManager.convert(SELECTED_VIDEO, options)
        cmds.progressWindow(edit=True, progress=90, status="Creating Maya image plane...")
        shape = MayaImagePlaneBuilder.build(first, panel, camera, SELECTED_VIDEO, options, info)
        cmds.text("ra_status", edit=True, label="Imported {} frames".format(count))
        notice("Ref Assist imported <hl>{}</hl> frames".format(count))
        update_ui()
        return shape
    except Exception as error:
        cmds.warning("Ref Assist import failed: " + str(error))
        cmds.text("ra_status", edit=True, label="Import failed: " + str(error)[:100])
    finally:
        cmds.progressWindow(endProgress=True)

def install_gui_drop_target():
    global DROP_WIDGET, DROP_FILTER
    QtCore, QtWidgets, wrapInstance = _qt_modules()
    import maya.OpenMayaUI as omui
    pointer = omui.MQtUtil.findControl("ra_dropTarget")
    if not pointer:
        cmds.warning("Ref Assist drop area unavailable. Use Browse Video.")
        return
    widget = wrapInstance(int(pointer), QtWidgets.QWidget)
    class DropFilter(QtCore.QObject):
        def eventFilter(self, watched, event):
            enum = getattr(QtCore.QEvent, "Type", QtCore.QEvent)
            if event.type() in (enum.DragEnter, enum.DragMove, enum.Drop):
                mime = event.mimeData()
                paths = [u.toLocalFile() for u in mime.urls() if u.isLocalFile()] if mime.hasUrls() else []
                paths = [x for x in paths if os.path.splitext(x)[1].lower() in VIDEO_EXTENSIONS]
                if paths:
                    event.acceptProposedAction()
                    if event.type() == enum.Drop:
                        choose_video(paths[0])
                    return True
            return False
    DROP_WIDGET = widget
    DROP_FILTER = DropFilter(widget)
    widget.setAcceptDrops(True)
    widget.installEventFilter(DROP_FILTER)

def _active_model_panel(preferred=None):
    """Find the model panel associated with the drop, or the focused panel."""
    if preferred and cmds.modelPanel(preferred, exists=True):
        return preferred
    panel = cmds.getPanel(withFocus=True)
    if panel and cmds.getPanel(typeOf=panel) == "modelPanel":
        return panel
    panels = cmds.getPanel(type="modelPanel") or []
    return panels[0] if panels else None


def _camera_for_panel(panel=None):
    panel = _active_model_panel(panel)
    if not panel:
        return None
    try:
        camera = cmds.modelEditor(panel, query=True, camera=True)
        if camera and cmds.objExists(camera):
            if cmds.nodeType(camera) == "transform":
                shapes = cmds.listRelatives(camera, shapes=True,
                                            type="camera", fullPath=True) or []
                return shapes[0] if shapes else camera
            return camera
    except RuntimeError:
        pass
    return None


def _camera_transform(camera_shape):
    """Return the transform belonging to a camera shape or transform."""
    if not camera_shape or not cmds.objExists(camera_shape):
        return None
    if cmds.nodeType(camera_shape) == "camera":
        parents = cmds.listRelatives(camera_shape, parent=True, fullPath=True) or []
        return parents[0] if parents else None
    if cmds.nodeType(camera_shape) == "transform":
        return camera_shape
    return None


def _create_camera_from_current(panel, video_path):
    """Create a camera matching the selected camera, or the current viewport camera."""
    source_transform = selected_outliner_camera() or _camera_transform(_camera_for_panel(panel))
    if not source_transform:
        cmds.warning("Select a camera or activate a viewport with a camera to copy.")
        return None
    source_shapes = cmds.listRelatives(source_transform, shapes=True, type="camera", fullPath=True) or []
    if not source_shapes:
        cmds.warning("Source node has no camera shape: {}".format(source_transform))
        return None
    source_shape = source_shapes[0]
    camera_transform = None
    try:
        base = os.path.splitext(os.path.basename(video_path))[0]
        safe_name = re.sub(r"[^A-Za-z0-9_]+", "_", base).strip("_") or "Reference"
        camera_transform, camera_shape = cmds.camera(name=safe_name + "_camera")

        # Copy rotation order before copying transforms. For unparented cameras,
        # copying channels gives the same numbers in the Channel Box.
        for attr in ("rotateOrder", "inheritsTransform"):
            try:
                cmds.setAttr(camera_transform + "." + attr,
                             cmds.getAttr(source_transform + "." + attr))
            except (RuntimeError, ValueError):
                pass
        for attr in ("translate", "rotate", "scale", "shear", "rotatePivot", "scalePivot",
                     "rotatePivotTranslate", "scalePivotTranslate"):
            try:
                value = cmds.getAttr(source_transform + "." + attr)[0]
                cmds.setAttr(camera_transform + "." + attr, *value)
            except (RuntimeError, TypeError, ValueError):
                pass
        # Preserve the actual view when the source is parented or constrained.
        world_matrix = cmds.xform(source_transform, query=True, worldSpace=True, matrix=True)
        cmds.xform(camera_transform, worldSpace=True, matrix=world_matrix)

        # Camera-shape settings, including optics, clipping and display options.
        shape_attrs = (
            "focalLength", "horizontalFilmAperture", "verticalFilmAperture",
            "horizontalFilmOffset", "verticalFilmOffset", "lensSqueezeRatio",
            "filmFit", "filmFitOffset", "overscan", "cameraScale",
            "nearClipPlane", "farClipPlane", "depthOfField", "focusDistance",
            "fStop", "focusRegionScale", "shutterAngle", "orthographic",
            "orthographicWidth", "displayFilmGate", "displayResolution",
            "displayGateMask", "displaySafeAction", "displaySafeTitle",
            "displayFieldChart", "displayFilmPivot", "displayFilmOrigin",
            "filmRollOrder", "filmRollValue", "filmTranslateH", "filmTranslateV",
            "preScale", "postScale", "shakeEnabled", "horizontalShake", "verticalShake"
        )
        for attr in shape_attrs:
            if not (cmds.attributeQuery(attr, node=source_shape, exists=True) and
                    cmds.attributeQuery(attr, node=camera_shape, exists=True)):
                continue
            try:
                if cmds.getAttr(camera_shape + "." + attr, settable=True):
                    value = cmds.getAttr(source_shape + "." + attr)
                    if isinstance(value, (list, tuple)):
                        value = value[0] if len(value) == 1 else value
                    if isinstance(value, (list, tuple)):
                        cmds.setAttr(camera_shape + "." + attr, *value)
                    else:
                        cmds.setAttr(camera_shape + "." + attr, value)
            except (RuntimeError, TypeError, ValueError):
                pass
        # Do not change the active viewport camera during import.
        return camera_transform
    except Exception as error:
        cmds.warning("Could not create matching camera: {}".format(error))
        if camera_transform and cmds.objExists(camera_transform):
            cmds.delete(camera_transform)
        return None


def _choose_import_camera(panel, video_path):
    """Return a camera transform, VIDEO_NO_CAMERA, or None on cancellation."""
    current = _camera_for_panel(panel)
    choice = cmds.confirmDialog(
        title="Image Sequence Placement",
        message=("Choose how the imported image plane should be placed."),
        button=["Use Current Camera", "Create New Camera", "No Camera (World Space)", "Cancel"],
        defaultButton="Use Current Camera", cancelButton="Cancel",
        dismissString="Cancel")
    if choice == "Use Current Camera":
        if current:
            return _camera_transform(current)
        cmds.warning("Could not determine the active viewport camera.")
        return None
    if choice == "Create New Camera":
        if not current:
            cmds.warning("Could not determine the active viewport camera to copy.")
            return None
        return _create_camera_from_current(panel, video_path)
    if choice == "No Camera (World Space)":
        return VIDEO_NO_CAMERA
    return None


def _reference_transform_name(source_path):
    """Make a Maya-safe transform name from a movie or numbered image frame."""
    stem = os.path.splitext(os.path.basename(source_path))[0]
    # Strip the terminal frame number (e.g. Run.0001, Run_0001, Run0001).
    if os.path.splitext(source_path)[1].lower() in IMAGE_EXTENSIONS:
        stem = re.sub(r"[._-]?\d+$", "", stem)
    stem = re.sub(r"[^A-Za-z0-9_]+", "_", stem).strip("_")
    if not stem:
        stem = "Reference"
    if not re.match(r"^[A-Za-z_]", stem):
        stem = "Ref_" + stem
    return stem


def _rename_imported_plane_transform(shape, transform, source_path):
    """Rename only a newly created image-plane transform, never a camera."""
    if not transform or not cmds.objExists(transform):
        return shape
    if cmds.listRelatives(transform, shapes=True, type="camera"):
        cmds.warning("Image plane shares a camera transform; camera name left unchanged.")
        return shape
    if not cmds.listRelatives(transform, shapes=True, type="imagePlane"):
        return shape
    try:
        renamed = cmds.rename(transform, _reference_transform_name(source_path))
        shapes = cmds.listRelatives(renamed, shapes=True, type="imagePlane", fullPath=True) or []
        return shapes[0] if shapes else shape
    except RuntimeError as error:
        cmds.warning("Could not name imported image plane: {}".format(error))
        return shape


def _create_image_plane_for_sequence(first_frame, panel=None, camera=None, source_path=None):
    """Create a camera-attached or free-standing image plane sequence."""
    world_space = camera == VIDEO_NO_CAMERA
    if camera is None:
        camera = _camera_for_panel(panel)
    if not world_space:
        if not camera or not cmds.objExists(camera):
            cmds.warning("Could not determine the camera for the image plane.")
            return None
        camera_transform = _camera_transform(camera)
        if not camera_transform:
            cmds.warning("The selected node is not a valid camera.")
            return None
        camera_shapes = cmds.listRelatives(
            camera_transform, shapes=True, type="camera", fullPath=True) or []
        if not camera_shapes:
            cmds.warning("Could not find the camera shape for {}.".format(camera_transform))
            return None
        camera_shape = camera_shapes[0]
    else:
        camera_transform = camera_shape = None

    try:
        # Initialise using the real first numbered image, not a hash pattern.
        if world_space:
            created = cmds.imagePlane(fileName=first_frame)
        else:
            created = cmds.imagePlane(camera=camera_transform,
                                      fileName=first_frame,
                                      showInAllViews=False)

        if isinstance(created, (list, tuple)):
            shape = next((node for node in created
                          if cmds.objExists(node) and
                          cmds.nodeType(node) == "imagePlane"), None)
            transform = next((node for node in created
                              if cmds.objExists(node) and
                              cmds.nodeType(node) == "transform"), None)
        else:
            shape = created if cmds.objExists(created) and cmds.nodeType(created) == "imagePlane" else None
            transform = None
        if not shape:
            if camera_shape:
                connected = cmds.listConnections(camera_shape, type="imagePlane") or []
                shape = connected[-1] if connected else None
        if not shape:
            raise RuntimeError("Maya did not return the newly created image plane.")
        if not transform:
            parents = cmds.listRelatives(shape, parent=True, fullPath=True) or []
            transform = parents[0] if parents else None

        if not cmds.attributeQuery("useFrameExtension", node=shape, exists=True):
            raise RuntimeError("This Maya image plane has no Use Image Sequence attribute.")
        # Match Maya's manual sequence workflow: load the first numbered
        # image with sequence mode off, then enable sequence mode.
        cmds.setAttr(shape + ".useFrameExtension", False)
        cmds.setAttr(shape + ".imageName", first_frame.replace("\\", "/"), type="string")
        cmds.setAttr(shape + ".useFrameExtension", True)
        cmds.dgdirty(shape + ".frameExtension")
        cmds.refresh(force=True)
        if world_space:
            # New world-space references use their transform as the positioning origin.
            for axis in ("X", "Y", "Z"):
                cmds.setAttr(shape + ".imageCenter" + axis, 0.0)
        if transform:
            shape = _rename_imported_plane_transform(shape, transform, source_path or first_frame)
            parents = cmds.listRelatives(shape, parent=True, fullPath=True) or []
            if parents:
                cmds.select(parents[0], replace=True)
        cmds.refresh(force=True)
        return shape
    except Exception as error:
        cmds.warning("Image plane creation failed: {}".format(error))
        return None


# Scene image-plane picker, independent of the main helper window.
PICKER_WINDOW = "ipoSceneImagePlanePicker"
PICKER_LIST = "ipoSceneImagePlaneList"

def refresh_image_plane_picker(*_):
    if not cmds.textScrollList(PICKER_LIST, exists=True):
        return
    previous = cmds.textScrollList(PICKER_LIST, query=True, selectItem=True) or []
    nodes = sorted(cmds.ls(type="imagePlane", long=True) or [])
    cmds.textScrollList(PICKER_LIST, edit=True, removeAll=True)
    for node in nodes:
        cmds.textScrollList(PICKER_LIST, edit=True, append=node)
    for node in previous:
        if node in nodes:
            cmds.textScrollList(PICKER_LIST, edit=True, selectItem=node)
    cmds.text("ipoPickerCount", edit=True,
              label="{} image plane(s) in scene".format(len(nodes)))

def select_picked_image_planes(*_):
    selected = cmds.textScrollList(PICKER_LIST, query=True, selectItem=True) or []
    valid = [node for node in selected if cmds.objExists(node)]
    if not valid:
        cmds.warning("Choose one or more image planes from the list.")
        return
    cmds.select(valid, replace=True)
    update_ui()

def show_image_plane_picker(*_):
    if cmds.window(PICKER_WINDOW, exists=True):
        cmds.deleteUI(PICKER_WINDOW)
    cmds.window(PICKER_WINDOW, title="Select Scene Image Planes",
                sizeable=True, widthHeight=(500, 400))
    cmds.columnLayout(adjustableColumn=True, rowSpacing=8)
    cmds.text(label="Select one or more image planes (Ctrl/Shift for multiple).",
              align="left")
    cmds.text("ipoPickerCount", label="", align="left")
    cmds.textScrollList(PICKER_LIST, allowMultiSelection=True, height=270,
                        doubleClickCommand=select_picked_image_planes)
    cmds.button(label="Select Highlighted Image Planes", height=32,
                command=select_picked_image_planes)
    cmds.button(label="Refresh Scene List", command=refresh_image_plane_picker)
    cmds.button(label="Close", command=lambda *_: cmds.deleteUI(PICKER_WINDOW))
    cmds.setParent("..")
    cmds.showWindow(PICKER_WINDOW)
    refresh_image_plane_picker()

def create_gui():
    if cmds.window(WINDOW, exists=True):
        cmds.deleteUI(WINDOW)
    cmds.window(WINDOW, title="Ref Assist", sizeable=True,
                resizeToFitChildren=False, widthHeight=(650, 650))
    cmds.scrollLayout(childResizable=True, verticalScrollBarThickness=16)
    cmds.columnLayout(adjustableColumn=True, rowSpacing=5)
    cmds.text(label="Select image-plane shapes or their transforms.", align="left")

    section("SEQUENCE IMPORTER")
    cmds.text(label="Drop video onto the area below or browse for a file.", align="left")
    cmds.button("ra_dropTarget", label="DROP VIDEO HERE", height=48, command=browse_video)
    cmds.text("ra_videoName", label="No video selected", align="left")
    cmds.text("ra_videoInfo", label="", align="left")
    cmds.button(label="Browse Video...", command=browse_video)
    cmds.optionMenuGrp("ra_format", label="Output Format", adjustableColumn=2, changeCommand=update_jpeg_quality_state)
    for item in ("PNG", "JPEG", "EXR"):
        cmds.menuItem(label=item)
    cmds.intSliderGrp("ra_quality", label="JPEG Quality", field=True, minValue=1, maxValue=100, value=85, enable=False)
    cmds.optionMenuGrp("ipo_videoFrameRate", label="Frame Rate", adjustableColumn=2)
    for rate in VIDEO_FRAME_RATE_OPTIONS:
        cmds.menuItem(label=rate)
    cmds.optionMenuGrp("ra_resolution", label="Resolution", adjustableColumn=2)
    for item in ("Original", "1080p", "4K"):
        cmds.menuItem(label=item)
    cmds.optionMenuGrp("ra_location", label="Output Location", adjustableColumn=2)
    for item in ("Project sourceimages", "Beside video"):
        cmds.menuItem(label=item)
    cmds.optionMenuGrp("ra_placement", label="Placement", adjustableColumn=2)
    for item in ("Current Camera", "Selected Camera (Outliner)", "New Camera", "World Space"):
        cmds.menuItem(label=item)
    cmds.button(label="Convert and Import Video", height=32, command=import_video)
    cmds.separator(height=8, style="in")
    cmds.text(label="Existing image sequence (no FFmpeg conversion):", align="left")
    cmds.button(label="Browse Image Sequence...", height=30, command=browse_sequence)
    cmds.text("ra_sequenceName", label="No image sequence selected", align="left")
    cmds.button(label="Attach Image Sequence", height=32, command=import_sequence)
    cmds.text("ra_status", label="", align="left", wordWrap=True, height=28)
    cmds.separator(height=18, style="none")
    end_section()
    cmds.button(label="Select Image Planes in Scene...", height=32, command=show_image_plane_picker)

    section("SIZE")
    cmds.floatSliderGrp("ipo_size", label="Size %", field=True,
        minValue=0.001, maxValue=200, fieldMinValue=0.001,
        fieldMaxValue=10000.0, value=100, precision=3,
        dragCommand=size_changed, changeCommand=size_changed)
    cmds.rowLayout(numberOfColumns=4, adjustableColumn=4)
    cmds.button(label="-25%", command=size_minus_25)
    cmds.button(label="-10%", command=size_minus_10)
    cmds.button(label="+10%", command=size_plus_10)
    cmds.button(label="+25%", command=size_plus_25)
    cmds.setParent("..")
    cmds.button(label="Reset Image Plane Size", command=reset_size)


    end_section()
    section("CAM PLANE SIZE (Plane is attached to Camera)")
    cmds.floatFieldGrp("ipo_scaleValue", numberOfFields=1, label="Current Scale", precision=3, enable=False)
    cmds.rowLayout(numberOfColumns=6, adjustableColumn=6)
    cmds.button(label="-1.0", command=scale_minus_1)
    cmds.button(label="-0.1", command=scale_minus_point1)
    cmds.button(label="-0.01", command=scale_minus_point01)
    cmds.button(label="+0.01", command=scale_plus_point01)
    cmds.button(label="+0.1", command=scale_plus_point1)
    cmds.button(label="+1.0", command=scale_plus_1)
    cmds.setParent("..")
    cmds.button(label="Refresh Current Scale", command=load_current_scale)

    end_section()
    section("POSITION")
    cmds.text("ipo_positionMode", label="Select an image plane.", align="left")
    cmds.text(label="Drag sliders for fine relative nudges; they recentre on release. Fields set absolute values.", align="left", wordWrap=True)
    cmds.button(label="Reset Position", height=32, command=reset_position)
    position_control("X")
    position_control("Y")
    position_control("Z", "Z")
    cmds.separator(height=6, style="none")

    end_section()
    section("MATCHING")
    cmds.text(label="Load a Source and Target. Match copies Source values to Target.", align="left")
    cmds.rowLayout(numberOfColumns=2, adjustableColumn=2)
    cmds.button(label="Load Selected as Source", command=load_source)
    cmds.button(label="Load Selected as Target", command=load_target)
    cmds.setParent("..")
    cmds.text("ipo_sourceLabel", label="Source: Not loaded", align="left")
    cmds.text("ipo_targetLabel", label="Target: Not loaded", align="left")
    cmds.rowLayout(numberOfColumns=2, adjustableColumn=2)
    cmds.button(label="Swap Source / Target", command=swap_match)
    cmds.button(label="Clear", command=clear_match)
    cmds.setParent("..")
    cmds.rowLayout(numberOfColumns=3, adjustableColumn=3)
    cmds.button(label="Match Position", command=match_position)
    cmds.button(label="Match Size", command=match_size)
    cmds.button(label="Match Position + Size", command=match_both)
    cmds.setParent("..")
    cmds.button(label="Match Image Plane Scale (Size X / Size Y)", command=match_image_plane_scale)
    cmds.text(label="Matched size becomes the Target's new 100% size baseline.", align="left")

    end_section()
    section("FRAME OFFSET")
    cmds.text(label="Nudge adds a relative change; Total sets the accumulated offset.", align="left")
    cmds.intSliderGrp("ipo_nudge", label="Nudge", field=True,
        minValue=-10, maxValue=10, fieldMinValue=-10000, fieldMaxValue=10000,
        dragCommand=nudge_drag, changeCommand=nudge_change)
    cmds.floatFieldGrp("ipo_total", numberOfFields=1, label="Total",
        precision=0, changeCommand=total_changed)
    cmds.rowLayout(numberOfColumns=2, adjustableColumn=2)
    cmds.button(label="Remember Offset", command=remember_offset)
    cmds.button(label="Return to Remembered Offset", command=restore_offset)
    cmds.setParent("..")
    cmds.button(label="Zero Total Offset", command=zero_total)

    end_section()
    section("SEQUENCE ALIGNMENT")
    cmds.button(label="Start Sequence at Current Frame", height=32, command=start_current)
    cmds.rowLayout(numberOfColumns=2, adjustableColumn=2)
    cmds.optionMenu("ipo_bookmarks")
    cmds.button(label="Refresh Bookmarks", command=populate_bookmarks)
    cmds.setParent("..")
    cmds.button(label="Align to Bookmark", command=align_bookmark)

    end_section()
    section("FREEZE FRAME")
    cmds.radioButtonGrp("ipo_freezeMode", numberOfRadioButtons=2,
        label="Freeze", labelArray2=("Current Image", "Sequence Frame"), select=1)
    cmds.floatFieldGrp("ipo_freezeValue", numberOfFields=1,
        label="Sequence Frame", value1=1, precision=0)
    cmds.rowLayout(numberOfColumns=2, adjustableColumn=2)
    cmds.button(label="Freeze", command=freeze_frame)
    cmds.button(label="Unfreeze", command=unfreeze_frame)
    cmds.setParent("..")

    end_section()
    section("ORIENTATION")
    cmds.button("ipo_flip", label="Flip Horizontally", command=flip_horizontal)
    cmds.text(label="Rotate selected world-space image planes in 90-degree steps (local axes).", align="left", wordWrap=True)
    for axis in ("X", "Y", "Z"):
        cmds.rowLayout(numberOfColumns=2, adjustableColumn=2)
        cmds.button(label="Rotate {} -90".format(axis), height=30,
                    command=lambda *_, a=axis: rotate_world_image_planes(a, -90))
        cmds.button(label="Rotate {} +90".format(axis), height=30,
                    command=lambda *_, a=axis: rotate_world_image_planes(a, 90))
        cmds.setParent("..")

    end_section()
    section("DISPLAY LAYER")
    cmds.text(
        label=(
            "Creates a visible Reference layer for each selected image plane, "
            "named after its transform with _LYR appended."
        ),
        align="left"
    )
    cmds.button(
        label="Add to Reference Display Layer",
        width=BUTTON_WIDTH,
        command=add_to_reference_display_layer
    )

    end_section()
    section("GENERAL")
    # A single-column layout avoids the bottom row being clipped at narrow widths.
    cmds.button(label="Refresh", height=28, command=refresh)
    cmds.button(label="Remove Offset", height=28, command=remove_offset)
    cmds.button(label="Close", height=28, command=close)
    cmds.separator(height=30, style="none")  # room below the last control
    end_section()  # end GENERAL rollout
    cmds.setParent("..")  # end content column
    cmds.setParent("..")  # end scroll layout
    cmds.showWindow(WINDOW)
    cmds.window(WINDOW, edit=True, sizeable=True)
    refresh()
    install_gui_drop_target()


create_gui()
