"""Convert the extracted Vortex Street AmiraMesh (.am) time steps to VTK ImageData (.vti)
plus a ParaView .pvd time series. Run with pvpython (needs vtk + numpy).

Usage: pvpython am_to_vti.py <data_dir>
<data_dir> holds flow_tXXXX.am files and index_map.txt ("<index> <filename>" per line).
Time value in the .pvd is the time-step index (0..101 in the full series).
"""
import os
import sys
import numpy as np
from vtkmodules.vtkCommonDataModel import vtkImageData
from vtkmodules.vtkIOXML import vtkXMLImageDataWriter
from vtkmodules.util import numpy_support

NX, NY, NZ = 192, 64, 48
BBOX = (-12.0, 20.0, -4.0, 4.0, 0.0, 6.0)  # from the .am header (uniform lattice)
NBYTES = NX * NY * NZ * 3 * 4


def read_am(path):
    with open(path, "rb") as f:
        raw = f.read()
    marker = raw.find(b"# Data section follows")
    start = raw.find(b"@1\n", marker) + 3  # raw float data begins right after the marker line
    head = raw[:start]
    assert b"BINARY-LITTLE-ENDIAN" in head and b"define Lattice 192 64 48" in head, path
    assert len(raw) - start >= NBYTES, path
    data = np.frombuffer(raw[start:start + NBYTES], dtype="<f4")
    # x varies fastest, then y, then z; 3 components per point
    return data.reshape(NZ, NY, NX, 3)


def main(d):
    entries = [l.split() for l in open(os.path.join(d, "index_map.txt")) if l.strip()]
    spacing = ((BBOX[1] - BBOX[0]) / (NX - 1), (BBOX[3] - BBOX[2]) / (NY - 1), (BBOX[5] - BBOX[4]) / (NZ - 1))
    pvd = ['<?xml version="1.0"?>', '<VTKFile type="Collection" version="0.1">', "<Collection>"]
    for idx, name in entries:
        v = read_am(os.path.join(d, name))
        img = vtkImageData()
        img.SetDimensions(NX, NY, NZ)
        img.SetOrigin(BBOX[0], BBOX[2], BBOX[4])
        img.SetSpacing(*spacing)
        arr = numpy_support.numpy_to_vtk(np.ascontiguousarray(v.reshape(-1, 3)), deep=True)
        arr.SetName("velocity")
        img.GetPointData().AddArray(arr)
        img.GetPointData().SetActiveVectors("velocity")
        out = "flow_%03d.vti" % int(idx)
        w = vtkXMLImageDataWriter()
        w.SetFileName(os.path.join(d, out))
        w.SetInputData(img)
        w.Write()
        pvd.append('<DataSet timestep="%d" file="%s"/>' % (int(idx), out))
        mag = np.linalg.norm(v, axis=-1)
        print(idx, name, "->", out, "|v| min/max %.4f %.4f" % (mag.min(), mag.max()))
    pvd += ["</Collection>", "</VTKFile>"]
    open(os.path.join(d, "vortex.pvd"), "w").write("\n".join(pvd) + "\n")
    print("wrote vortex.pvd with", len(entries), "time steps")


if __name__ == "__main__":
    main(sys.argv[1])
