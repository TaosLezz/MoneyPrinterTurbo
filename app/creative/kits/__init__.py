"""Allow-listed scene kits. A storyboard can only name a kit listed here.

Kit ``x`` is two files:

``kits/x.py``
    Runs in the app. Defines ``SUMMARY`` (one paragraph the planner reads),
    ``METHOD`` ("blender" or "motion2d"), ``ASSETS`` (names from assets.py) and
    a pydantic model ``Params`` with bounds on every field. ``assets(params)``
    may name further assets that only some parameters need.
``blender/x.py`` or ``motion2d/x.py``
    Draws it. Defines ``build(ctx)`` as described in blender/runner.py and
    render.py. Receives only parameters that ``Params`` accepted.

Storyboards carry data, never code: nothing here evaluates model output.
"""

from importlib import import_module

KITS = ("globe", "trench_section", "thin_layers", "abyss", "creature_lineup", "infographic", "stick_figure")


def kit(name: str):
    if name not in KITS:
        raise ValueError(f"Unknown kit {name!r}. Available: {', '.join(KITS)}")
    module = import_module(f"{__name__}.{name}")
    if module.METHOD not in ("blender", "motion2d"):
        raise ValueError(f"{name}: unsupported method")
    return module


def available() -> dict[str, object]:
    """Kits whose files are present, so a partial checkout still works."""
    found = {}
    for name in KITS:
        try:
            found[name] = kit(name)
        except ModuleNotFoundError as exc:
            if exc.name != f"{__name__}.{name}":
                raise
    return found


def validate(shot) -> dict:
    """Normalised parameters for one shot, or ValueError naming the shot."""
    module = kit(shot.kit)
    if module.METHOD != shot.method.value:
        raise ValueError(f"{shot.id}: kit {shot.kit} is {module.METHOD}")
    try:
        return module.Params.model_validate(shot.params).model_dump(mode="json")
    except ValueError as exc:
        raise ValueError(f"{shot.id}: {exc}") from None
