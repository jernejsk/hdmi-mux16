"""Geometry shared by routing and verification of the main-board crossover."""
import math
import pcbnew


def banks(board):
    vias = [t.GetPosition() for t in board.GetTracks()
            if t.Type() == pcbnew.PCB_VIA_T and t.GetNetname().startswith('MUX_')
            and t.GetNetname()[-3:-1] in ('CK', 'D0', 'D1', 'D2') and t.GetNetname()[-1] in 'PN']
    if len(vias) != 16:
        raise ValueError('Expected 16 crossover vias')
    ordered = sorted((pcbnew.ToMM(q.y), pcbnew.ToMM(q.x)) for q in vias)
    row = sorted((x, y) for y, x in ordered[:8])
    column = [(x, y) for y, x in ordered[8:]]
    if row[-1][1] != row[0][1] or len({x for x, _ in column}) != 1:
        raise ValueError('Check crossover orientation')
    return row, column


def bounds(board):
    row, col = banks(board)
    return (math.floor(row[0][0])-3, math.floor(row[0][1])-1,
            math.ceil(col[0][0])+2, math.ceil(col[-1][1])+3)


def plane_webs(board):
    """Sample actual filled GND copper along bisectors of adjacent TMDS pairs."""
    row, col = banks(board)
    for z in board.Zones():
        if z.GetZoneName() != 'GND plane' or z.GetNetname() != 'GND':
            continue
        layer = z.GetLayer()
        for name, points in [('row', row), ('column', col)]:
            for i in (1, 3, 5):
                x, y = [(a+b)/2 for a, b in zip(points[i], points[i+1])]
                # Test a continuous 0.12 mm strip across the signal-via line,
                # sampled every 10 um, extending 0.43 mm in both directions.
                def filled(dx, dy):
                    p = pcbnew.VECTOR2I(round((x+dx/100)*1e6), round((y+dy/100)*1e6))
                    return z.HitTestFilledArea(layer, p, 0)
                continuous = all(filled(j, k) if name == 'row' else filled(k, j)
                                 for k in range(-43, 44) for j in range(-6, 7))
                yield board.GetLayerName(layer), name, round(x, 4), round(y, 4), continuous
