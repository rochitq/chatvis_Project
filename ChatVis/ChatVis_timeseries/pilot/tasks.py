"""The 12 task specifications (3 x 2 x 2 design) for the time-series validation study.

Single source of truth: prompts, the validator and the analysis all read from here.
Time values in the dataset are time-step indices (see tools/am_to_vti.py).
"""

TIME_SETS = {
    "early": [0, 1, 2, 3, 4],
    "middle": [45, 46, 47, 48, 49],
    "sparse": [0, 25, 50, 75, 100],
}
QUANTITIES = ("velocity_magnitude", "vorticity_magnitude")
COLOR_POLICIES = ("fixed", "automatic")

# Fixed slice, camera, image size and naming shared by every task.
SLICE_ORIGIN = (4.0, 0.0, 3.0)
SLICE_NORMAL = (0.0, 0.0, 1.0)
IMAGE_SIZE = (800, 400)
DATA_FILE = "vortex.pvd"


def build_tasks():
    """Return the 12 tasks in the order of the project's feedback-response table."""
    tasks = []
    n = 0
    for set_name, times in TIME_SETS.items():
        for quantity in QUANTITIES:
            for policy in COLOR_POLICIES:
                n += 1
                tid = "task%02d" % n
                tasks.append({
                    "id": tid,
                    "time_set": set_name,
                    "times": times,
                    "quantity": quantity,
                    "color_policy": policy,
                    "files": ["%s-t%03d.png" % (tid, t) for t in times],
                })
    return tasks


if __name__ == "__main__":
    for t in build_tasks():
        print(t["id"], t["time_set"], t["times"], t["quantity"], t["color_policy"])
