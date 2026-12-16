"""Small UE 4.26 Windows cooked-package writer for EmoteMirror. Python 3.9+."""
import hashlib
import struct
import zlib
from dataclasses import dataclass

CORE = '/Script/CoreUObject'
ENGINE = '/Script/Engine'
UMG = '/Script/UMG'
GAME = '/Script/Mordhau'
MOD_NAME = 'EmoteMirror'
ROOT = f'/Game/Mordhau/Maps/{MOD_NAME}/'
TAG = bytes.fromhex('c1832a9e')


def ints(*values):
    return struct.pack('<' + 'i' * len(values), *values)


def string(s):
    return ints(len(s) + 1) + s.encode('ascii') + b'\0'


def name_entry(s):
    # FNameEntrySerialized, ANSI non-case-preserving and UTF-32 case-preserving hashes
    h = 0
    for b in s.upper().encode('ascii'):
        v = ((h ^ b) & 255) << 24
        for _ in range(8):
            v = ((v << 1) ^ (0x04c11db7 if v >> 31 else 0)) & 0xffffffff
        h = (h >> 8) ^ v
    return string(s) + struct.pack('<HH', h & 65535, zlib.crc32(s.encode('utf-32le')) & 65535)


def pak(files):
    """Legacy FPakInfo v5, uncompressed entries, relative to the game's Content tree."""
    data = bytearray()
    index = bytearray(string('../../../Mordhau/Content/' + ROOT[6:]) + ints(len(files)))
    for path, content in sorted(files.items()):
        meta = struct.pack('<QQI', len(content), len(content), 0)
        meta += hashlib.sha1(content).digest() + bytes(5)
        index += string(path) + struct.pack('<Q', len(data)) + meta
        data += bytes(8) + meta + content
    footer = struct.pack('<BIIQQ', 0, 0x5A6F12E1, 5, len(data), len(index))
    return bytes(data + index + footer + hashlib.sha1(index).digest())


@dataclass(frozen=True)
class Expr:
    # Script pointers occupy 8 bytes at runtime, but use package indices or
    # FFieldPaths on disk. Jump destinations must use runtime offsets.
    data: bytes
    size: int


def seq(*parts):
    parts = [p if isinstance(p, Expr) else Expr(p, len(p)) for p in parts]
    return Expr(b''.join(p.data for p in parts), sum(p.size for p in parts))


def ptr(index):
    return Expr(ints(index), 8)


def obj(index):
    return seq(b'\x20', ptr(index))


def number(n):
    return seq(b'\x1d', ints(n))


def literal(s):
    return seq(b'\x1f', s.encode('ascii'), b'\0')


def context(target, value, result_field=None):
    return seq(b'\x19', target, ints(value.size), result_field or Expr(bytes(8), 8), value)


SELF = seq(b'\x17')
NULL = seq(b'\x2a')


class Package:
    def __init__(self, base, events, widget=False):
        self.base, self.events, self.widget = base, events, widget
        self.names, self.imports, self.exports = {}, {}, []
        self.class_id = len(events) + 1
        self.parent = 'UserWidget' if widget else 'Actor'
        self.meta = 'WidgetBlueprintGeneratedClass' if widget else 'BlueprintGeneratedClass'
        self.module = UMG if widget else ENGINE
        self.fields = {}
        self.name(ROOT + base)

    def name(self, value, number=0):
        return ints(self.names.setdefault(value, len(self.names)), number)

    def imp(self, module, typ, outer, name):
        key = (module, typ, outer, name)
        return self.imports.setdefault(key, -len(self.imports) - 1)

    def package(self, path):
        return self.imp(CORE, 'Package', 0, path)

    def cls(self, name, module=ENGINE):
        return self.imp(CORE, 'Class', self.package(module), name)

    def struct(self, name, module=ENGINE):
        return self.imp(CORE, 'ScriptStruct', self.package(module), name)

    def bp(self, path, widget=False):
        return self.imp(UMG if widget else ENGINE,
                        'WidgetBlueprintGeneratedClass' if widget else 'BlueprintGeneratedClass',
                        self.package(path), path.split('/')[-1] + '_C')

    def default(self, name, module=ENGINE):
        return self.imp(module, name, self.package(module), 'Default__' + name)

    def function(self, owner, name):
        return self.imp(CORE, 'Function', owner, name)

    def field(self, owner, name):
        return Expr(ints(1) + self.name(name) + ints(owner), 8)

    def prop(self, name, spec, member=False, param=False):
        kind, size, ref = spec
        flags = 0x94 if param else (0x10004 if member else 0)
        body = self.name(kind + 'Property') + self.name(name)
        body += ints(0x200001 if member else 1, 1, size)
        body += struct.pack('<QH', flags, 0) + self.name('None') + b'\0'
        if kind in ('Struct', 'Object', 'Byte'):
            body += ints(ref)
        return body

    def tagged_obj(self, name, ref):
        return self.name(name) + self.name('ObjectProperty') + ints(4, 0) + b'\0' + ints(ref)

    def export(self, name, cls, parent, template, outer, flags, data, deps, suffix=0):
        self.exports.append(((cls, parent, template, outer), self.name(name, suffix), flags, data, deps))

    def finish(self):
        cid = self.class_id
        assert len(self.exports) == cid - 1
        cdo = cid + 1
        parent, meta = self.cls(self.parent, self.module), self.cls(self.meta, self.module)
        dparent, dmeta = self.default(self.parent, self.module), self.default(self.meta, self.module)
        none = self.name('None')
        klass = self.base + '_C'
        refs = list(range(1, cid))
        body = self.tagged_obj('WidgetTree', cid + 3) if self.widget else b''
        body += none + ints(0, parent, len(refs), *reversed(refs), len(self.fields))
        for name, spec in self.fields.items():
            body += self.prop(name, spec, member=True)
        body += ints(0, 0, len(refs))
        for i, event in enumerate(self.events, 1):
            body += self.name(event) + ints(i)
        body += ints(0xa41810 if self.widget else 0x840814, self.cls('Object', CORE))
        body += self.name('Engine') + ints(0, 0, 0) + none + ints(1, cdo)
        deps = list(dict.fromkeys([parent, dparent] + [s[2] for s in self.fields.values() if s[2]]))
        self.export(klass, meta, parent, dmeta, 0, 9, body,
                    (deps, refs + ([cid + 3] if self.widget else []), [meta, dmeta], [parent]))
        defaults = b''
        if self.widget:
            defaults += self.name('bHasScriptImplementedPaint') + self.name('BoolProperty') + bytes(10)
            defaults += self.name('bHasScriptImplementedTick') + self.name('BoolProperty') + bytes(8) + b'\x01\x00'
        self.export('Default__' + klass, cid, 0, dparent, 0, 49, defaults + none,
                    ([], [], [cid, dparent], []))
        if self.widget:
            canvas, tree = self.cls('CanvasPanel', UMG), self.cls('WidgetTree', UMG)
            dc, dt = self.default('CanvasPanel', UMG), self.default('WidgetTree', UMG)
            self.export('CanvasPanel', canvas, 0, dc, cid + 3, 8, none + ints(0),
                        ([], [], [canvas, dc], [cid + 3]), 1)
            self.export('WidgetTree', tree, 0, dt, cid, 8,
                        self.tagged_obj('RootWidget', cid + 2) + none + ints(0),
                        ([], [cid + 2], [tree, dt], [cid]))
        return self.serialize()

    def serialize(self):
        imports = b''.join(self.name(m) + self.name(t) + ints(o) + self.name(n)
                           for m, t, o, n in self.imports)
        names = b''.join(map(name_entry, self.names))
        n, count = len(self.names), len(self.exports)
        io = 193 + len(names)
        eo = io + len(imports)
        dep = eo + count * 104
        registry = dep + 4 * count
        preload = registry + 4
        deps = [i for *_, groups in self.exports for g in groups for i in g]
        start = preload + 4 * len(deps)
        ex, data, first = b'', b'', 0
        for j, (head, name, flags, payload, groups) in enumerate(self.exports):
            sizes = list(map(len, groups))
            ex += ints(*head) + name + ints(flags) + struct.pack('<qq', len(payload), start + len(data))
            ex += ints(0, 0, int(self.widget and j >= self.class_id - 1)) + bytes(28)
            ex += ints(first, *sizes)
            first += sum(sizes)
            data += payload
        guid = hashlib.sha256(names + imports + ex + data).digest()[:16]
        header = TAG + ints(-7, 0, 0, 0, 0, start) + string('None')
        header += ints(-2147483648, n, 193, 0, 0, count, eo, len(self.imports), io, dep, 0, 0, 0, 0)
        header += guid + ints(1, count, n) + bytes(36) + guid[:4]
        header += ints(0, registry, start + len(data), 0, 0, 0, len(deps), preload)
        assert len(header) == 193
        header += names + imports + ex + bytes(4 * count + 4) + ints(*deps)
        assert len(header) == start
        return {self.base + '.uasset': header, self.base + '.uexp': data + TAG}


def object_type(cls):
    return ('Object', 8, cls)


BYTE = ('Byte', 1, 0)


class Event:
    def __init__(self, package, name):
        self.p, self.name = package, name
        self.id = len(package.exports) + 1
        assert package.events[self.id - 1] == name
        self.locals, self.labels, self.patches = {}, {}, []
        self.code, self.pc = bytearray(), 0
        self.params = {}
        if name == 'Tick':
            self.params = {'MyGeometry': ('Struct', 56, package.struct('Geometry', '/Script/SlateCore')),
                           'InDeltaTime': ('Float', 4, 0)}

    def emit(self, expr):
        self.code += expr.data
        self.pc += expr.size

    def label(self, dest):
        assert dest not in self.labels
        self.labels[dest] = self.pc

    def jump(self, dest, unless=None):
        self.patches.append((len(self.code) + 1, dest))
        self.emit(seq(b'\x06' if unless is None else b'\x07', ints(0), unless or b''))

    def ref(self, name):
        if name in self.locals:
            return self.p.field(self.id, name)
        assert name in self.p.fields
        return self.p.field(self.p.class_id, name)

    def var(self, name):
        return seq(b'\x00' if name in self.locals else b'\x01', self.ref(name))

    def set(self, name, value):
        spec = self.locals.get(name) or self.p.fields[name]
        op = b'\x5f' if spec[0] == 'Object' else seq(b'\x0f', self.ref(name))
        self.emit(seq(op, self.var(name), value))

    def finish(self):
        p = self.p
        self.label('done')
        self.emit(seq(b'\x04\x0b\x53'))
        for offset, label in self.patches:
            struct.pack_into('<i', self.code, offset, self.labels[label])
        superfunc = p.function(p.cls(p.parent, p.module), self.name)
        template = p.default('Function', CORE)
        cls = p.cls('Function', CORE)
        body = p.name('None') + ints(0, superfunc, 0, len(self.params) + len(self.locals))
        for key, spec in self.params.items():
            body += p.prop(key, spec, param=True)
        for key, spec in self.locals.items():
            body += p.prop(key, spec)
        flags = 0x08020808 if p.widget else 0x08080800
        body += ints(self.pc, len(self.code)) + self.code + ints(flags, 0, 0)
        # Native imports must be created before bytecode is resolved. Blueprint
        # classes must also be serialized before resolving their FFieldPaths.
        serial = [superfunc] + [i for (_, t, _, _), i in p.imports.items()
                               if t in ('BlueprintGeneratedClass', 'WidgetBlueprintGeneratedClass', 'ScriptStruct')]
        create = [i for (_, t, _, _), i in p.imports.items()
                  if t != 'Package' and i not in serial] + [self.id]
        p.export(self.name, cls, superfunc, template, p.class_id, 1, body,
                 (serial, create, [], [p.class_id, superfunc]))
