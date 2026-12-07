"""Visual blocks for the concept engine. Each block: render(p, t, ctx) -> RGBA PIL image (1080x1080),
drawn centred at screen (540, 780). p = interpolated params dict. ctx = {'ch','br','font'}."""
from . import phyllotaxis, slices, curve, grid, typed, scale, tiling
REGISTRY = {'phyllotaxis': phyllotaxis.render, 'slices': slices.render, 'curve': curve.render, 'grid': grid.render, 'typed': typed.render, 'scale': scale.render, 'tiling': tiling.render}
