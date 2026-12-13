"""Board construction helpers shared by the main and Phase 0 boards (pcbnew API)."""
import math
import os
import subprocess

import pcbnew

from sexp import find, find1, parse

GEN = os.path.dirname(os.path.abspath(__file__))
LIBDIR = os.path.normpath(os.path.join(GEN, '..', 'hw', 'lib'))
FPDIR = '/usr/share/kicad/footprints'
MM = pcbnew.FromMM
F, B, IN1, IN2 = pcbnew.F_Cu, pcbnew.B_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu


def mm(v):
    return pcbnew.ToMM(v)


def read_netlist(sch, out):
    os.makedirs(os.path.dirname(out), exist_ok=True)
    subprocess.run(['kicad-cli', 'sch', 'export', 'netlist', '--format', 'kicadsexpr', '-o', out, sch],
                   check=True, stdout=subprocess.DEVNULL)
    n = parse(open(out).read())
    comps = []
    for c in find(find1(n, 'components'), 'comp'):
        fields = {}
        fl = find1(c, 'fields')
        if fl:
            for f in find(fl, 'field'):
                fields[find1(f, 'name')[1]] = f[2] if len(f) > 2 else ''
        props = {find1(p, 'name')[1]: (find1(p, 'value')[1] if find1(p, 'value') else '')
                 for p in find(c, 'property')}
        sp = find1(c, 'sheetpath')
        comps.append(dict(ref=find1(c, 'ref')[1], value=find1(c, 'value')[1],
                          fp=find1(c, 'footprint')[1] if find1(c, 'footprint') else '',
                          fields=fields, props=props, sheet=find1(sp, 'names')[1], sheet_ts=find1(sp, 'tstamps')[1],
                          uuid=find1(c, 'tstamps')[1]))
    nets = []
    for net in find(find1(n, 'nets'), 'net'):
        nets.append((find1(net, 'name')[1].split('/')[-1],
                     [(find1(x, 'ref')[1], find1(x, 'pin')[1]) for x in find(net, 'node')]))
    return comps, nets


class Pcb:
    def __init__(self, path, comps, nets, sheetfiles):
        self.path = path
        self.b = pcbnew.NewBoard(path)
        self.b.SetCopperLayerCount(4)
        for lay, name in ((IN1, 'In1.GND'), (IN2, 'In2.GND')):
            self.b.SetLayerName(lay, name)
            self.b.SetLayerType(lay, pcbnew.LT_POWER)
        self.comps = {c['ref']: c for c in comps}
        self.nets = dict(nets)
        self.netmap = {}
        self.fps = {}
        self.pin_net = {}
        for name, nodes in nets:
            for r, p in nodes:
                self.pin_net[(r, p)] = name
        self.sheetfiles = sheetfiles
        self._build()

    @classmethod
    def load(cls, path):
        """wrap an existing board file"""
        self = cls.__new__(cls)
        self.path = path
        self.b = pcbnew.LoadBoard(path)
        self.fps = {fp.GetReference(): fp for fp in self.b.GetFootprints()}
        for fp in self.fps.values():
            fp.BuildCourtyardCaches()
        self.netmap = {str(k): v for k, v in self.b.GetNetsByName().items()}
        self.comps = {r: dict(ref=r, value=fp.GetValue(), sheet='/%s/' % fp.GetSheetname())
                      for r, fp in self.fps.items()}
        return self

    def _build(self):
        for name in self.nets:
            ni = pcbnew.NETINFO_ITEM(self.b, name)
            self.b.Add(ni)
            self.netmap[name] = ni
        for ref, c in sorted(self.comps.items()):
            if not c['fp']:
                continue
            lib, name = c['fp'].split(':')
            libdir = os.path.join(LIBDIR, lib + '.pretty') if lib == 'hdmi-mux16' else os.path.join(FPDIR, lib + '.pretty')
            fp = pcbnew.FootprintLoad(libdir, name)
            if fp is None:
                raise SystemExit('footprint not found: ' + c['fp'])
            fp.SetFPID(pcbnew.LIB_ID(lib, name))
            fp.SetReference(ref)
            fp.SetValue(c['value'])
            for k in ('LCSC', 'MPN', 'Port', 'Function', 'I2C'):
                if k in c['fields']:
                    fp.SetField(k, c['fields'][k])
                    fp.GetField(k).SetVisible(False)
            fp.SetPath(pcbnew.KIID_PATH(c['sheet_ts'] + c['uuid']))
            sheet = c['sheet'].strip('/').split('/')[-1]
            fp.SetSheetname(sheet)
            fp.SetSheetfile(self.sheetfiles.get(sheet, ''))
            dnp = 'dnp' in c['props']
            attrs = fp.GetAttributes()
            if dnp or 'exclude_from_bom' in c['props']:
                attrs |= pcbnew.FP_EXCLUDE_FROM_BOM
            if dnp or ref[:1] in ('H',) or ref.startswith(('TP', 'FID')):
                attrs |= pcbnew.FP_EXCLUDE_FROM_POS_FILES
            fp.SetAttributes(attrs)
            if dnp:
                fp.SetDNP(True)
            fp.Reference().SetTextSize(pcbnew.VECTOR2I(MM(0.6), MM(0.6)))
            fp.Reference().SetTextThickness(MM(0.1))
            self.b.Add(fp)
            self.fps[ref] = fp
        for name, nodes in self.nets.items():
            for r, p in nodes:
                fp = self.fps.get(r)
                if not fp:
                    continue
                for pad in fp.Pads():
                    if pad.GetNumber() == p:
                        pad.SetNet(self.netmap[name])

    # ---------------- placement
    def put(self, ref, x, y, rot=0):
        fp = self.fps[ref]
        fp.SetOrientationDegrees(rot)
        fp.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
        return fp

    def pos(self, ref):
        p = self.fps[ref].GetPosition()
        return mm(p.x), mm(p.y)

    def pad(self, ref, num):
        for pad in self.fps[ref].Pads():
            if pad.GetNumber() == num:
                p = pad.GetPosition()
                return mm(p.x), mm(p.y)
        raise KeyError((ref, num))

    def pads_of(self, ref):
        return {p.GetNumber(): p for p in self.fps[ref].Pads()}

    def net(self, name):
        return self.netmap[name]

    def net_of(self, ref, num):
        return self.pin_net.get((ref, num))

    def refs_on(self, net):
        return self.nets.get(net, [])

    def bbox(self, ref):
        fp = self.fps[ref]
        cy = fp.GetCourtyard(pcbnew.F_CrtYd)
        bb = cy.BBox() if cy.OutlineCount() else fp.GetBoundingBox(False)
        return mm(bb.GetLeft()), mm(bb.GetTop()), mm(bb.GetRight()), mm(bb.GetBottom())

    # ---------------- copper
    def track(self, net, pts, layer=F, width=0.15, locked=True):
        n = self.netmap[net] if isinstance(net, str) else net
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            if abs(x0 - x1) < 1e-6 and abs(y0 - y1) < 1e-6:
                continue
            t = pcbnew.PCB_TRACK(self.b)
            t.SetStart(pcbnew.VECTOR2I(MM(x0), MM(y0)))
            t.SetEnd(pcbnew.VECTOR2I(MM(x1), MM(y1)))
            t.SetLayer(layer)
            t.SetWidth(MM(width))
            t.SetNet(n)
            t.SetLocked(locked)
            self.b.Add(t)

    def via(self, net, x, y, dia=0.5, drill=0.3, locked=True):
        v = pcbnew.PCB_VIA(self.b)
        v.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
        v.SetWidth(MM(dia))
        v.SetDrill(MM(drill))
        v.SetLayerPair(F, B)
        v.SetNet(self.netmap[net] if isinstance(net, str) else net)
        v.SetLocked(locked)
        self.b.Add(v)
        return v

    def outline(self, w, h, r=2.0):
        pts = []
        for cx, cy, a0 in ((w - r, r, -90), (w - r, h - r, 0), (r, h - r, 90), (r, r, 180)):
            for k in range(0, 91, 15):
                a = math.radians(a0 + k)
                pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
            s = pcbnew.PCB_SHAPE(self.b, pcbnew.SHAPE_T_SEGMENT)
            s.SetStart(pcbnew.VECTOR2I(MM(x0), MM(y0)))
            s.SetEnd(pcbnew.VECTOR2I(MM(x1), MM(y1)))
            s.SetLayer(pcbnew.Edge_Cuts)
            s.SetWidth(MM(0.1))
            self.b.Add(s)

    def zone(self, net, layer, poly, prio=0, clearance=0.25, thermal=True, name=''):
        z = pcbnew.ZONE(self.b)
        z.SetLayer(layer)
        if net:
            z.SetNet(self.netmap[net])
        z.SetAssignedPriority(prio)
        z.SetLocalClearance(MM(clearance))
        z.SetMinThickness(MM(0.2))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL if thermal else pcbnew.ZONE_CONNECTION_FULL)
        z.SetThermalReliefGap(MM(0.25))
        z.SetThermalReliefSpokeWidth(MM(0.3))
        if name:
            z.SetZoneName(name)
        ol = z.Outline()
        ol.NewOutline()
        for x, y in poly:
            ol.Append(MM(x), MM(y))
        self.b.Add(z)
        return z

    def keepout(self, layers, poly, tracks=True, vias=True, pads=False, pours=True, fps=False, name=''):
        z = pcbnew.ZONE(self.b)
        z.SetIsRuleArea(True)
        ls = pcbnew.LSET()
        for l in layers:
            ls.AddLayer(l)
        z.SetLayerSet(ls)
        z.SetDoNotAllowTracks(tracks)
        z.SetDoNotAllowVias(vias)
        z.SetDoNotAllowPads(pads)
        z.SetDoNotAllowZoneFills(pours)
        z.SetDoNotAllowFootprints(fps)
        if name:
            z.SetZoneName(name)
        ol = z.Outline()
        ol.NewOutline()
        for x, y in poly:
            ol.Append(MM(x), MM(y))
        self.b.Add(z)
        return z

    def save(self):
        self.b.Save(self.path)
