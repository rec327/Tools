MAYA SILHOUETTE TOOL - MAYA 2027

Install maya_silhouette_tool.py in your Maya 2027 scripts folder. Restart Maya.

Python GUI runtime command:
import maya_silhouette_tool; maya_silhouette_tool.show_silhouette_gui()

Python toggle runtime command:
import maya_silhouette_tool; maya_silhouette_tool.silhouette_toggle()

MEL runtime command alternative:
python("import maya_silhouette_tool; maya_silhouette_tool.silhouette_toggle()");

GUI includes Include/Exclude, controller colour, silhouette darkness (0-255),
and background brightness (0-255; default 245). Brightness changes while
silhouette is active; the previous background colours are restored on OFF.
Manipulator override: scale 3.0, handle size 40, restored on OFF.

IMPORTANT: Maya displayRGBColor changes global background colours. Do not
close Maya while silhouette is ON. Normal OFF restores captured values,
but a crash/forced exit can leave preferences modified.
Test in a saved scene. Python syntax checked, not Maya-runtime tested.
