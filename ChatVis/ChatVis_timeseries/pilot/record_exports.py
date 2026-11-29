"""Run a generated ParaView script and record what each export really contained.

    pvpython record_exports.py <script.py> <records.json>

Before the script runs, paraview.simple.SaveScreenshot and SaveAnimation are wrapped. For every call the wrapper
records the file name, the view time, the coloured array, the colour-map range in effect, the data range of the
coloured scalar at that time, and the requested image resolution. The wrapped call still runs unchanged.
The script itself is executed unmodified with runpy.
"""
import json
import os
import runpy
import sys
import time
import traceback

import paraview.simple as pvs

RECORDS = {"frames": [], "animations": [], "script_error": None}
_out_path = None


def _flush():
    with open(_out_path, "w") as f:
        json.dump(RECORDS, f, indent=2, default=str)


def _plain(v):
    """String property values come back quoted (e.g. "'Magnitude'"); return the bare text.

    Only a matching pair of outer quotes is removed, so a value that itself contains a quote -
    "Grow and update on 'Apply'" - is not mangled into "Grow and update on 'Apply".
    """
    if v is None:
        return None
    s = str(v)
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
        s = s[1:-1]
    return s


def _view_info(view):
    info = {"view_time": None, "color_array": None, "assoc": None, "lut_range": None,
            "lut_auto_mode": None, "data_range": None, "vector_mode": None, "pipeline": None}
    try:
        info["view_time"] = float(view.ViewTime)
    except Exception:
        pass
    try:
        for rep in view.Representations:
            if not getattr(rep, "Visibility", 0):
                continue
            ca = list(rep.ColorArrayName)
            if len(ca) < 2 or not ca[1]:
                continue
            assoc, name = ca[0], ca[1]
            lut = pvs.GetColorTransferFunction(name)
            pts = list(lut.RGBPoints)
            vmode = _plain(getattr(lut, "VectorMode", None))
            info.update({"color_array": name, "assoc": assoc, "lut_range": [pts[0], pts[-4]],
                         "lut_auto_mode": _plain(getattr(lut, "AutomaticRescaleRangeMode", None)),
                         "vector_mode": vmode})
            src = rep.Input if hasattr(rep, "Input") else None
            chain, s = [], src
            while s is not None and len(chain) < 12:
                chain.append(s.GetXMLName() if hasattr(s, "GetXMLName") else str(s))
                s = getattr(s, "Input", None)
            info["pipeline"] = chain
            try:
                src.UpdatePipeline(info["view_time"])
                data = src.PointData if assoc == "POINTS" else src.CellData
                arr = data[name]
                comp = 0
                if arr.GetNumberOfComponents() > 1:
                    comp = -1 if vmode == "Magnitude" else int(getattr(lut, "VectorComponent", 0))
                info["data_range"] = list(arr.GetRange(comp))
            except Exception as e:  # keep recording even if the data range cannot be read
                info["data_range_error"] = repr(e)
            break
    except Exception as e:
        info["view_error"] = repr(e)
    return info


def _wrap_screenshot(orig):
    def wrapper(filename, viewOrLayout=None, *args, **kwargs):
        rec = {"file": os.path.basename(str(filename)), "wall": time.time()}
        try:
            view = viewOrLayout if viewOrLayout is not None else pvs.GetActiveView()
            if hasattr(view, "GetViews"):  # a layout
                views = view.GetViews()
                view = views[0] if views else pvs.GetActiveView()
            rec.update(_view_info(view))
            rec["scene_time"] = float(pvs.GetAnimationScene().TimeKeeper.Time)
            res = kwargs.get("ImageResolution")
            rec["resolution_arg"] = list(res) if res else None
        except Exception as e:
            rec["record_error"] = repr(e)
        result = orig(filename, viewOrLayout, *args, **kwargs) if viewOrLayout is not None else orig(filename, *args, **kwargs)
        RECORDS["frames"].append(rec)
        _flush()
        return result
    return wrapper


def _wrap_animation(orig):
    def wrapper(filename, viewOrLayout=None, *args, **kwargs):
        RECORDS["animations"].append({"file": os.path.basename(str(filename)),
                                      "kwargs": {k: str(v) for k, v in kwargs.items()}})
        _flush()
        return orig(filename, viewOrLayout, *args, **kwargs) if viewOrLayout is not None else orig(filename, *args, **kwargs)
    return wrapper


def main(script, out):
    global _out_path
    _out_path = out
    pvs.SaveScreenshot = _wrap_screenshot(pvs.SaveScreenshot)
    pvs.SaveAnimation = _wrap_animation(pvs.SaveAnimation)
    _flush()
    try:
        runpy.run_path(script, run_name="__main__")
    except SystemExit:
        pass
    except BaseException:
        RECORDS["script_error"] = traceback.format_exc()
        _flush()
        traceback.print_exc()
        sys.exit(1)
    _flush()


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
