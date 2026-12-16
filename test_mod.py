"""Read the actual distribution and exercise its Kismet control flow with fake game objects."""
import hashlib
import io
import struct
import unittest
from pathlib import Path

import build
from ue426 import pak


class Reader(io.BytesIO):
    def i(self):
        return struct.unpack('<i', self.read(4))[0]

    def string(self):
        data = self.read(self.i())
        assert data[-1] == 0
        return data[:-1].decode()


def unpack(data):
    enc, magic, ver, start, size, digest = struct.unpack('<BIIQQ20s', data[-45:])
    assert (enc, magic, ver) == (0, 0x5a6f12e1, 5)
    index = data[start:-45]
    assert len(index) == size and hashlib.sha1(index).digest() == digest
    r = Reader(index)
    assert r.string() == '../../../Mordhau/Content/Mordhau/Maps/EmoteMirror/'
    files = {}
    for _ in range(r.i()):
        name = r.string()
        offset, length, raw, comp, sha, encrypted, block = struct.unpack('<QQQI20sBI', r.read(53))
        assert length == raw and not (comp or encrypted or block)
        assert data[offset:offset+53] == bytes(8) + index[r.tell()-45:r.tell()]
        blob = data[offset+53:offset+53+length]
        assert hashlib.sha1(blob).digest() == sha
        files[name] = blob
    assert not r.read()
    return files


def decode(files, base):
    header = files[base + '.uasset']
    payload = files[base + '.uexp']
    assert payload[-4:] == header[:4] == bytes.fromhex('c1832a9e')
    h = Reader(header)
    h.seek(24)
    assert h.i() == len(header)
    h.seek(41)
    count, name_pos, _, _, nex, exp_pos, nim, imp_pos, dep_pos = struct.unpack('<9i', h.read(36))
    h.seek(169)
    assert h.i() == len(header) + len(payload) - 4
    h.seek(185)
    ndeps, deps = h.i(), h.i()
    assert deps + 4 * ndeps == len(header)
    h.seek(name_pos)
    names = []
    for _ in range(count):
        names.append(h.string())
        h.read(4)
    assert h.tell() == imp_pos
    objects = {}
    for i in range(nim):
        _, _, _, _, outer, name, _ = struct.unpack('<7i', h.read(28))
        assert -nim <= outer <= nex
        objects[-i-1] = names[name]
    assert h.tell() == exp_pos
    exports = {}
    end = 0
    for i in range(nex):
        rec = struct.unpack('<7iqq15i', h.read(104))
        name = objects[i+1] = names[rec[4]]
        assert rec[8] == end + len(header)
        exports[name] = payload[end:end+rec[7]]
        end += rec[7]
        assert rec[-5] + sum(rec[-4:]) <= ndeps
    assert h.tell() == dep_pos and end == len(payload) - 4
    h.seek(deps)
    assert all(h.i() in objects for _ in range(ndeps))
    klass = exports[base + '_C']
    assert names[struct.unpack_from('<i', klass, len(klass)-36)[0]] == 'Engine'
    assert names[struct.unpack_from('<i', klass, len(klass)-16)[0]] == 'None'
    assert objects[struct.unpack('<i', klass[-4:])[0]] == 'Default__' + base + '_C'
    functions = {}
    for event in ('ReceiveBeginPlay', 'Destruct', 'Construct', 'Tick'):
        if event not in exports:
            continue
        r = Reader(exports[event])
        r.seek(20)
        for _ in range(r.i()):
            kind = names[r.i()]
            assert kind in ('ObjectProperty', 'StructProperty', 'FloatProperty', 'IntProperty', 'ByteProperty')
            r.read(43 if kind in ('FloatProperty', 'IntProperty') else 47)
        mem, disk = r.i(), r.i()
        code = Script(r.read(disk), objects, names)
        functions[event] = code.parse(mem)
        assert len(r.read()) == 12
    return functions


class Script(Reader):
    def __init__(self, data, objects, names):
        super().__init__(data)
        self.objects, self.names, self.pc = objects, names, 0

    def name(self):
        index = self.i()
        assert self.i() == 0
        self.pc += 12
        return self.names[index]

    def field(self):
        count = self.i()
        self.pc += 8
        if not count:
            assert self.i() == 0
            return
        assert count == 1
        field = self.names[self.i()]
        assert self.i() == 0 and self.i() in self.objects
        return field

    def expr(self):
        token = self.read(1)[0]
        self.pc += 1
        if token in (0, 1):
            return ('var', self.field())
        if token in (6, 7):
            self.pc += 4
            dest = self.i()
            return ('jump', dest, self.expr() if token == 7 else False)
        if token in (0x0f, 0x5f):
            if token == 0x0f:
                self.field()
            return ('set', self.expr(), self.expr())
        if token == 0x19:
            target = self.expr()
            size = self.i()
            self.pc += 4
            self.field()
            start = self.pc
            value = self.expr()
            assert self.pc - start == size
            return ('context', target, value)
        if token == 0x42:
            return ('field', self.field(), self.expr())
        if token == 0x6b:
            return ('index', self.expr(), self.expr())
        if token == 0x21:
            return self.name()
        if token in (0x20, 0x2e, 0x2f, 0x1c, 0x68, 0x1b):
            if token == 0x1b:
                obj = self.name()
            else:
                obj = self.objects[self.i()]
                self.pc += 8
            if token == 0x20:
                return obj
            if token == 0x2e:
                return ('cast', obj, self.expr())
            if token == 0x2f:
                assert obj == 'Key' and self.i() == 32
                self.pc += 5
                key = self.expr()
                assert self.read(1) == b'\x30'
                return key
            args = []
            while self.getvalue()[self.tell()] != 0x16:
                args.append(self.expr())
            self.read(1)
            self.pc += 1
            return ('call', obj, *args)
        if token == 0x1f:
            s = self.getvalue()[self.tell():].split(b'\0', 1)[0]
            self.read(len(s)+1)
            self.pc += len(s)+1
            return s.decode()
        if token == 0x24:
            self.pc += 1
            return self.read(1)[0]
        if token == 0x1d:
            self.pc += 4
            return self.i()
        if token == 0x1e:
            self.pc += 4
            return struct.unpack('<f', self.read(4))[0]
        return {0x17: 'self', 0x27: True, 0x28: False, 0x2a: None, 4: 'return', 11: 'void', 0x53: 'end'}[token]

    def parse(self, size):
        code = {}
        while self.tell() < len(self.getvalue()):
            address = self.pc
            code[address] = self.expr()
        assert self.pc == size and list(code.values())[-3:] == ['return', 'void', 'end']
        assert all(op[1] in code for op in code.values() if isinstance(op, tuple) and op[0] == 'jump')
        return code


class TestMod(unittest.TestCase):
    JOIN_HINT = ('EmoteMirror', 'EmoteMirror: F6 to mirror emotes, F7 for voice lines')

    @classmethod
    def setUpClass(cls):
        data = (Path(__file__).parent / 'dist/EmoteMirror.pak').read_bytes()
        assert data == pak({**build.loader(), **build.widget()})
        files = unpack(data)
        assert len(files) == 4
        assert 'ReceiveBeginPlay' in decode(files, build.LOADER)
        cls.code = decode(files, build.WIDGET)['Tick']
        cls.next_pc = dict(zip(cls.code, list(cls.code)[1:]))

    def setUp(self):
        self.me = {'type': 'MordhauCharacter', 'motion': None, 'ReplicatedVoiceCommand': 0}
        self.leader = dict(self.me)
        self.panel = {'isPlayer': True, 'LastPlayerState': {'PawnPrivate': self.leader}}
        self.pc = {'type': 'MordhauPlayerController'}
        self.hud_ready = True
        self.gs = {'type': 'MordhauGameState', 'bDisableClientMods': False}
        self.official = False
        self.values, self.actions, self.messages = {}, [], []
        self.movement = []
        self.traces = []
        self.chat = []
        self.voice_requests = []
        self.voice_results = []
        self.stopped_audio = []
        self.cooldown_writes = []
        self.now = 0.0
        self.delay_start = self.delay_cancel = False
        self.can_emote = True

    def step(self, key=False):
        self.now += 1 / 60
        self.keys = key if isinstance(key, tuple) else ('F6' if key is True else key,)
        pc = 0
        for _ in range(50000):
            op = self.code[pc]
            if op == 'return':
                return
            pc = self.next_pc[pc]
            if op[0] == 'jump':
                if not self.evaluate(op[2]):
                    pc = op[1]
            elif op[0] == 'set':
                target, value = op[1], self.evaluate(op[2])
                dest = self.values
                if target[0] == 'context':
                    dest = self.evaluate(target[1])
                    self.assertIs(dest, self.me)
                    target = target[2]
                    self.assertEqual(target[1], 'NextAllowedVoiceCommandTime')
                    self.cooldown_writes.append(value)
                self.assertEqual(target[0], 'var')
                dest[target[1]] = value
            else:
                self.evaluate(op)
        self.fail('Tick did not return')

    def evaluate(self, op, ctx=None):
        if not isinstance(op, tuple):
            return op
        kind, name, *args = op
        if kind == 'var':
            return (self.values if ctx is None else ctx).get(name, 0)
        if kind == 'context':
            return self.evaluate(args[0], self.evaluate(name))
        if kind == 'field':
            return self.evaluate(args[0])[name]
        if kind == 'index':
            return self.evaluate(name)[self.evaluate(args[0])]
        if kind == 'cast':
            obj = self.evaluate(args[0])
            return obj if obj and obj['type'] == name else None
        assert kind == 'call'
        args = [self.evaluate(arg) for arg in args]
        if name in ('RequestJump', 'StartCrouching', 'StopCrouching'):
            self.assertIs(ctx, self.me)
            self.assertFalse(args)
            self.movement.append(name)
            if name != 'RequestJump':
                ctx['bIsCrouched'] = ctx['bWantsCrouch'] = name == 'StartCrouching'
            return
        if name == 'RequestVoiceCommand':
            self.assertIs(ctx, self.me)
            command, allow_queue = args
            self.assertIs(allow_queue, False)
            self.voice_requests.append(command)
            if self.voice_results and ctx.get('NextAllowedVoiceCommandTime', 0) <= self.now:
                audio = self.voice_results.pop(0)
                if audio is not None:
                    ctx['audio'] = audio
                    ctx['NextAllowedVoiceCommandTime'] = self.now + 1
            return
        if name == 'Stop':
            self.assertIs(ctx, self.me['audio'])
            self.stopped_audio.append(ctx)
            return
        if name == 'RequestEmote':
            self.actions.append(('start', *args))
            if not self.delay_start:
                self.local_gesture(len(self.actions), args[0])
            return
        if name == 'RequestFeint':
            self.actions.append(('stop',))
            if not self.delay_cancel:
                ctx['motion'] = None
            return
        if name == 'SendMessageToChatbox':
            self.assertEqual(ctx['type'], 'BP_MordhauHUD_C')
            self.chat.append(tuple(args))
            return
        return {
            'GetPlayerController': lambda *_: self.pc, 'GetPlayerCharacter': lambda *_: self.me,
            'IsValid': lambda obj: bool(obj), 'GetGameState': lambda *_: self.gs,
            'IsOfficialServer': lambda: self.official,
            'IsInputKeyDown': lambda k: k in self.keys,
            'PrintToConsoleAndLog': lambda text, skip: self.traces.append(text),
            'GetCurrentLevelName': lambda *_: 'TestMap', 'Conv_ByteToString': str, 'Conv_IntToString': str,
            'GetObjectName': lambda obj: obj['type'],
            'GetHUD': lambda: {'type': 'BP_MordhauHUD_C', 'TargetInfo': self.panel} if self.hud_ready else None,
            'GetIsDead': lambda: ctx.get('dead', False), 'GetMotion': lambda: ctx['motion'],
            'IsLocallyControlled': lambda: ctx is self.me,
            'IsAirborne': lambda: ctx.get('airborne', False),
            'GetVelocity': lambda: {'Z': ctx.get('vertical', 0.0)},
            'CanJump': lambda: ctx.get('canJump', True),
            'CanEmote': lambda: self.can_emote, 'GetCurrentNetMotion': lambda: ctx['net'],
            'GetRealTimeSeconds': lambda *_: self.now,
            'Add_FloatFloat': lambda a, b: a+b, 'Less_FloatFloat': lambda a, b: a<b,
            'Conv_StringToText': str,
            'GetPlayerName': lambda: ctx.get('name', 'Tester'), 'ClientMessageBP': self.messages.append,
            'Concat_StrStr': lambda a, b: a+b, 'Not_PreBool': lambda x: not x,
            'EqualEqual_ObjectObject': lambda a, b: a is b, 'EqualEqual_ByteByte': lambda a, b: a == b,
            'Percent_ByteByte': lambda a, b: a % b, 'Less_ByteByte': lambda a, b: a < b,
            'Divide_ByteByte': lambda a, b: a // b, 'Conv_ByteToInt': int,
            'Add_IntInt': lambda a, b: a+b, 'Less_IntInt': lambda a, b: a<b,
            'EqualEqual_IntInt': lambda a, b: a == b, 'EqualEqual_NameName': lambda a, b: a == b,
            'GetLastVoiceCommand': lambda: ctx.get('audio'), 'Array_Length': len,
        }[name](*args)

    def gesture(self, seq, emote):
        self.leader.update(motion={'type': 'EmoteMotion'}, net={'Id': seq, 'MotionType': 10, 'MotionParam0': emote})

    def local_gesture(self, seq, emote):
        self.me.update(motion={'type': 'EmoteMotion'}, net={'Id': seq, 'MotionParam0': emote})

    @staticmethod
    def audio(command, variant):
        return {'type': 'AudioComponent', 'InstanceParameters': [
            {'ParamName': 'SubType', 'IntParam': variant},
            {'ParamName': 'Other', 'IntParam': 42},
            {'ParamName': 'Type', 'IntParam': command},
        ]}

    def test_join_hint_waits_for_game_state_and_hud_without_a_spawn(self):
        state, self.gs = self.gs, None
        character, self.me = self.me, None
        self.step()
        self.gs = state
        self.hud_ready = False
        self.step()
        self.assertFalse(self.chat)
        self.hud_ready = True
        self.step()
        self.assertEqual(self.chat, [self.JOIN_HINT])
        self.me = character
        self.step()
        self.me = dict(character)
        for _ in range(60):
            self.step()
        self.assertEqual(self.chat, [self.JOIN_HINT])
        self.assertFalse(self.messages)

    def test_join_hint_repeats_on_new_game_state(self):
        self.step()
        self.gs = dict(self.gs)
        self.step()
        self.step()
        self.assertEqual(self.chat, [self.JOIN_HINT, self.JOIN_HINT])

    def test_local_chat_once_per_selection(self):
        self.step(True)
        self.step()
        self.gesture(5, 1)
        self.step()
        self.assertEqual(self.chat, [self.JOIN_HINT, ('EmoteMirror', 'Mirroring Tester')])

    def test_jump_once_per_takeoff_alongside_gestures_and_voice(self):
        self.step(('F6', 'F7'))
        self.leader.update(airborne=True, vertical=320, ReplicatedVoiceCommand=0x27)
        self.gesture(4, 8)
        self.step()
        self.assertEqual(self.movement, ['RequestJump'])
        self.assertEqual(self.voice_requests, [7])
        self.assertEqual(self.actions, [('start', 8)])
        for velocity in (240, 40, 0, -180):
            self.leader['vertical'] = velocity
            self.step()
        self.assertEqual(self.movement, ['RequestJump'])
        self.leader['airborne'] = False
        self.step()
        self.leader.update(airborne=True, vertical=300)
        self.step()
        self.assertEqual(self.movement, ['RequestJump', 'RequestJump'])

    def test_no_late_jump_on_selection_fall_or_blocked_takeoff(self):
        self.leader.update(airborne=True, vertical=200)
        self.step('F6')
        self.step()
        for velocity, airborne, allowed in [(-50, False, True), (0, False, True),
                                            (200, True, True), (200, False, False)]:
            self.leader['airborne'] = False
            self.step()
            self.me.update(airborne=airborne, canJump=allowed)
            self.leader.update(airborne=True, vertical=velocity)
            self.step()
            self.me.update(airborne=False, canJump=True)
            self.step()
        self.assertFalse(self.movement)

    def test_crouch_on_selection_stand_and_stop(self):
        self.leader['bIsCrouched'] = True
        self.step('F6')
        self.step()
        self.assertEqual(self.movement, ['StartCrouching'])
        self.leader['bIsCrouched'] = False
        self.step()
        self.step()
        self.leader['bIsCrouched'] = True
        self.step()
        self.step('F6')
        self.step()
        self.assertEqual(self.movement, ['StartCrouching', 'StopCrouching'] * 2)

    def test_retarget_releases_crouch_and_ignores_midair_jump(self):
        self.leader['bIsCrouched'] = True
        self.step('F6')
        self.step()
        other = dict(self.leader, airborne=True, vertical=240, bIsCrouched=False)
        self.panel['LastPlayerState']['PawnPrivate'] = other
        self.step('F6')
        self.assertEqual(self.movement, ['StartCrouching', 'StopCrouching'])
        other.update(airborne=False, bIsCrouched=True)
        self.step()
        other['dead'] = True
        self.step()
        self.assertEqual(self.movement, ['StartCrouching', 'StopCrouching'] * 2)

    def test_f6_does_not_release_manual_crouch(self):
        for key in ('bIsCrouched', 'bWantsCrouch'):
            with self.subTest(key=key):
                self.setUp()
                self.me[key] = True
                self.leader['bIsCrouched'] = True
                self.step('F6')
                self.leader['bIsCrouched'] = False
                self.step()
                self.step('F6')
                self.assertFalse(self.movement)

    def test_manual_stand_and_recrouch_is_not_released(self):
        self.leader['bIsCrouched'] = True
        self.step('F6')
        self.me.update(bIsCrouched=False, bWantsCrouch=False)
        self.step()
        self.me.update(bIsCrouched=True, bWantsCrouch=True)
        self.step()
        self.step('F6')
        self.assertEqual(self.movement, ['StartCrouching'])
        self.assertTrue(self.me['bIsCrouched'])

    def test_movement_cleanup_on_loss_of_control_or_server_restriction(self):
        for reason in ('disabled', 'controller', 'respawn'):
            with self.subTest(reason=reason):
                self.setUp()
                self.leader['bIsCrouched'] = True
                self.step('F6')
                if reason == 'disabled':
                    self.gs['bDisableClientMods'] = True
                elif reason == 'controller':
                    self.pc = None
                else:
                    self.me = dict(self.me)
                self.leader.update(airborne=True, vertical=320)
                self.step()
                self.assertFalse(self.values['Following'])
                self.assertFalse(self.values['CrouchOwned'])
                expected = ['StartCrouching'] if reason == 'respawn' else ['StartCrouching', 'StopCrouching']
                self.assertEqual(self.movement, expected)

    def test_voice_alone_holds_lock_and_stops_on_empty_space(self):
        self.leader['ReplicatedVoiceCommand'] = 0x37
        self.gesture(5, 1)
        self.step('F7')
        self.panel['isPlayer'] = False
        self.step('F7')
        self.assertFalse(self.voice_requests)
        self.leader['ReplicatedVoiceCommand'] = 0x47
        self.leader.update(bIsCrouched=True, airborne=True, vertical=320)
        self.step('F7')
        self.step('RightShift')
        self.assertIn(f'[EmoteMirror {build.VERSION}] Probe remote ReplicatedVoiceCommand=71', self.traces)
        self.step('F7')
        self.leader['ReplicatedVoiceCommand'] = 0x2a
        self.step()
        self.assertEqual(self.voice_requests, [7])
        self.assertFalse(self.movement)
        self.assertFalse(self.actions)
        self.assertEqual(self.chat, [self.JOIN_HINT, ('EmoteMirror', 'Mirroring voice lines of Tester'),
                                     ('EmoteMirror', 'Stopped mirroring voice lines')])

    def test_voice_retarget_and_stop_leave_emote_target_active(self):
        self.step('F6')
        self.step('F7')
        other = dict(self.leader, ReplicatedVoiceCommand=0x16)
        self.panel['LastPlayerState'] = {'PawnPrivate': other, 'name': 'Second'}
        self.step()
        self.gesture(4, 8)
        self.step('F7')
        self.assertEqual(self.chat[-1], ('EmoteMirror', 'Mirroring voice lines of Second'))
        self.leader['ReplicatedVoiceCommand'] = 0x3a
        self.step()
        self.assertFalse(self.voice_requests)
        other['ReplicatedVoiceCommand'] = 0x25
        self.step()
        self.step('F7')
        self.assertEqual(self.chat[-1], ('EmoteMirror', 'Stopped mirroring voice lines'))
        other['ReplicatedVoiceCommand'] = 0x16
        self.gesture(5, 2)
        self.step()
        self.assertEqual(self.voice_requests, [5])
        self.assertEqual(self.actions, [('start', 8), ('start', 2)])
        self.assertIs(self.values['Leader'], self.leader)

    def test_voice_variants_and_emote_in_same_tick(self):
        self.step('F6')
        self.step('F7')
        self.gesture(4, 8)
        for packed in (0x17, 0x27, 0x2f, 0xff, 0x8a, 0x00, 0xee):
            self.leader['ReplicatedVoiceCommand'] = packed
            self.step()
            self.step()
        self.assertEqual(self.voice_requests, [7, 7, 10, 0, 14])
        self.assertEqual(self.actions, [('start', 8)])
        self.assertEqual(len(self.chat), 3)

    def test_exact_voice_retries_and_emote_in_one_tick(self):
        self.step(('F6', 'F7'))
        self.gesture(4, 8)
        first, second, match = [self.audio(7, variant) for variant in (0, 3, 2)]
        self.voice_results = [first, second, match]
        self.leader['ReplicatedVoiceCommand'] = 0x27
        self.step()
        self.assertEqual(self.voice_requests, [7, 7, 7])
        self.assertEqual(self.stopped_audio, [first, second])
        self.assertIs(self.me['audio'], match)
        self.assertEqual(self.cooldown_writes, [0, 0])
        self.assertGreater(self.me['NextAllowedVoiceCommandTime'], self.now)
        self.assertEqual(self.actions, [('start', 8)])
        self.assertIn(f'[EmoteMirror {build.VERSION}] Matched voice variant=2', self.traces)
        self.now += 2
        self.step()
        self.assertEqual(len(self.voice_requests), 3)

    def test_first_voice_match_including_zero_and_high_variant(self):
        self.step('F7')
        for variant in (15, 0, 1):
            self.now += 2
            self.leader['ReplicatedVoiceCommand'] = variant << 4
            self.voice_results = [self.audio(0, variant)]
            self.step()
            self.assertIn(f'[EmoteMirror {build.VERSION}] Matched voice variant={variant}', self.traces)
        self.assertEqual(self.voice_requests, [0, 0, 0])
        self.assertFalse(self.stopped_audio)
        self.assertFalse(self.cooldown_writes)

    def test_rejected_voice_leaves_previous_speech_alone(self):
        self.step('F7')
        playing = self.audio(7, 1)
        self.me.update(audio=playing, NextAllowedVoiceCommandTime=1.0)
        self.voice_results = [self.audio(7, 2)]
        self.leader['ReplicatedVoiceCommand'] = 0x27
        self.step()
        self.now += 2
        self.step()
        self.assertIs(self.me['audio'], playing)
        self.assertEqual(self.voice_requests, [7])
        self.assertFalse(self.cooldown_writes)
        self.assertFalse(self.stopped_audio)

    def test_declined_retry_restores_cooldown(self):
        self.step('F7')
        wrong = self.audio(7, 0)
        self.voice_results = [wrong, None]
        self.leader['ReplicatedVoiceCommand'] = 0x27
        self.step()
        self.assertEqual(self.voice_requests, [7, 7])
        self.assertEqual(self.stopped_audio, [wrong])
        self.assertEqual(self.cooldown_writes, [0, self.now + 1])
        self.assertEqual(self.me['NextAllowedVoiceCommandTime'], self.now + 1)

    def test_missing_or_unrelated_audio_never_retries(self):
        for audio in ({}, {'InstanceParameters': []}, self.audio(5, 1), self.audio(7, -1),
                      {'InstanceParameters': [{'ParamName': 'Type', 'IntParam': 7}]}):
            with self.subTest(audio=audio):
                self.setUp()
                self.step('F7')
                self.voice_results = [audio]
                self.leader['ReplicatedVoiceCommand'] = 0x27
                self.step()
                self.assertEqual(self.voice_requests, [7])
                self.assertFalse(self.cooldown_writes)
                self.assertFalse(self.stopped_audio)
                self.assertIn(f'[EmoteMirror {build.VERSION}] Voice variant unconfirmed', self.traces)

    def test_unavailable_voice_variant_is_bounded(self):
        self.step('F7')
        self.voice_results = [self.audio(10, 0) for _ in range(build.MAX_VOICE_ATTEMPTS + 1)]
        self.leader['ReplicatedVoiceCommand'] = 0x8a
        self.step()
        self.step()
        self.assertEqual(self.voice_requests, [10] * build.MAX_VOICE_ATTEMPTS)
        self.assertEqual(len(self.stopped_audio), build.MAX_VOICE_ATTEMPTS - 1)
        self.assertEqual(len(self.voice_results), 1)
        self.assertGreater(self.me['NextAllowedVoiceCommandTime'], self.now)

    def test_voice_survives_emote_transfer_and_delayed_cancellation(self):
        self.step('F7')
        self.step('F6')
        self.step()
        self.gesture(1, 2)
        other = dict(self.leader)
        self.panel['LastPlayerState'] = {'PawnPrivate': other, 'name': 'Second'}
        self.leader['ReplicatedVoiceCommand'] = 0x3a
        self.step('F6')
        self.assertEqual(self.chat[-1], ('EmoteMirror', 'Mirroring emotes of Second'))
        self.step()
        self.delay_cancel = True
        self.step('F6')
        self.assertEqual(self.chat[-1], ('EmoteMirror', 'Stopped mirroring emotes'))
        self.leader['ReplicatedVoiceCommand'] = 0x25
        for _ in range(30):
            self.step()
        self.assertFalse(self.values['Following'])
        self.leader['ReplicatedVoiceCommand'] = 0x16
        self.step()
        self.assertEqual(self.voice_requests, [10, 5, 6])
        self.assertEqual(self.actions, [('start', 2), ('stop',), ('stop',)])

    def test_different_targets_die_independently(self):
        other = dict(self.leader)
        self.step('F6')
        self.panel['LastPlayerState'] = {'PawnPrivate': other, 'name': 'Second'}
        self.step('F7')
        other['dead'] = True
        self.gesture(1, 3)
        self.step()
        self.assertEqual(self.chat[-1], ('EmoteMirror', 'Stopped mirroring voice lines'))
        self.assertEqual(self.actions, [('start', 3)])
        other['dead'] = False
        self.step('F7')
        self.leader['dead'] = True
        self.step()
        self.assertEqual(self.chat[-1], ('EmoteMirror', 'Stopped mirroring emotes'))
        other['ReplicatedVoiceCommand'] = 0x16
        self.step()
        self.assertEqual(self.voice_requests, [6])
        self.assertEqual(self.actions, [('start', 3), ('stop',)])

    def test_simultaneous_presses_and_independent_release(self):
        self.step(('F6', 'F7'))
        self.step('F7')
        self.step(('F6', 'F7'))
        self.assertFalse(self.values['Following'])
        self.assertTrue(self.values['VoiceEnabled'])
        self.assertEqual(len(self.chat), 4)
        self.step()
        self.step('F7')
        self.assertFalse(self.values['VoiceEnabled'])

    def test_missed_selection_does_not_interrupt_other_target(self):
        self.step('F7')
        self.panel['isPlayer'] = False
        self.leader['ReplicatedVoiceCommand'] = 0x17
        self.step('F6')
        self.assertEqual(self.voice_requests, [7])
        self.assertTrue(self.values['VoiceEnabled'])
        self.assertFalse(self.values.get('Following'))
        self.step('F7')
        self.panel['isPlayer'] = True
        self.step('F6')
        self.panel['isPlayer'] = False
        self.gesture(1, 3)
        self.step('F7')
        self.assertEqual(self.actions, [('start', 3)])
        self.assertFalse(self.values['VoiceEnabled'])

    def test_voice_stops_before_request_on_death_or_server_restriction(self):
        for reason in ('official', 'disabled', 'local death', 'target death'):
            with self.subTest(reason=reason):
                self.setUp()
                self.step('F7')
                self.official = reason == 'official'
                self.gs['bDisableClientMods'] = reason == 'disabled'
                self.me['dead'] = reason == 'local death'
                self.leader['dead'] = reason == 'target death'
                self.leader['ReplicatedVoiceCommand'] = 0x36
                self.step()
                self.assertFalse(self.voice_requests)
                self.assertFalse(self.values['VoiceEnabled'])
                self.assertEqual(self.chat[-1], ('EmoteMirror', 'Stopped mirroring voice lines'))

    def test_delayed_start_is_cancelled_on_remote_stop(self):
        self.delay_start = True
        self.gesture(3, 0)
        self.step(True)
        self.step()
        self.local_gesture(57, 0)
        self.step()
        self.leader['motion'] = None
        self.step()
        self.assertEqual(self.actions, [('start', 0), ('stop',)])

    def test_stop_before_start_visible(self):
        self.delay_start = True
        self.gesture(3, 9)
        self.step(True)
        self.step()
        self.step(True)
        self.local_gesture(77, 9)
        self.step()
        self.assertEqual(self.actions, [('start', 9), ('stop',)])
        self.assertFalse(self.values['Following'])

    def test_replace_in_one_tick_with_delayed_game_confirmation(self):
        self.delay_start = True
        self.gesture(20, 2)
        self.step(True)
        self.local_gesture(50, 2)
        self.gesture(21, 14)
        self.step()
        self.assertEqual(self.actions, [('start', 2), ('start', 14)])
        self.assertTrue(self.values['Pending'])
        self.local_gesture(51, 14)
        self.step()
        self.assertEqual(self.values['LocalId'], 51)
        self.assertFalse(self.values['Pending'])
        self.leader['motion'] = None
        self.step()
        self.assertEqual(self.actions, [('start', 2), ('start', 14), ('stop',)])

    def test_identical_repeat_waits_for_new_id(self):
        self.gesture(1, 8)
        self.step(True)
        self.delay_start = True
        self.gesture(2, 8)
        self.step()
        self.assertTrue(self.values['Pending'])
        self.local_gesture(89, 8)
        self.step()
        self.assertFalse(self.values['Pending'])
        self.assertEqual(self.values['LocalId'], 89)

    def test_refused_replacement_cancels_old_without_replay(self):
        self.gesture(1, 8)
        self.step(True)
        self.delay_start = True
        self.gesture(2, 14)
        self.step()
        self.assertEqual(self.actions, [('start', 8), ('start', 14)])
        self.now += .06
        self.step()
        self.delay_start = False
        for _ in range(60):
            self.step()
        self.assertEqual(self.actions, [('start', 8), ('start', 14), ('stop',)])

    def test_no_delayed_start_after_cooldown(self):
        self.gesture(1, 3)
        self.can_emote = False
        self.step(True)
        self.can_emote = True
        self.step()
        self.assertFalse(self.actions)

    def test_retarget_same_sequence_and_stop_chat(self):
        self.gesture(3, 5)
        self.step(True)
        self.step()
        second = dict(self.leader)
        self.panel['LastPlayerState'] = {'PawnPrivate': second, 'name': 'Second'}
        self.step(True)
        self.assertIs(self.values['Leader'], second)
        self.assertEqual(self.chat, [self.JOIN_HINT, ('EmoteMirror', 'Mirroring Tester'),
                                     ('EmoteMirror', 'Mirroring Second')])
        self.assertEqual(self.actions, [('start', 5), ('start', 5)])
        self.step()
        self.step(True)
        self.step()
        self.assertFalse(self.values['Following'])
        self.assertEqual(self.chat[-1], ('EmoteMirror', 'Stopped mirroring'))
        self.assertEqual(len(self.chat), 4)
        self.assertEqual(self.actions[-1], ('stop',))

    def test_retarget_idle_cancels_gesture_and_looking_away_stops(self):
        self.gesture(1, 3)
        self.step(True)
        self.step()
        second = {'type': 'MordhauCharacter', 'motion': None}
        self.panel['LastPlayerState'] = {'PawnPrivate': second, 'name': 'Other'}
        self.step(True)
        self.assertIs(self.values['Leader'], second)
        self.assertEqual(self.actions, [('start', 3), ('stop',)])
        self.assertEqual(self.chat[-1], ('EmoteMirror', 'Mirroring Other'))
        self.step()
        self.panel['isPlayer'] = False
        self.step(True)
        self.assertFalse(self.values['Following'])
        self.assertEqual(self.chat[-1], ('EmoteMirror', 'Stopped mirroring'))

    def test_manual_takeover_not_replaced(self):
        self.gesture(1, 8)
        self.step(True)
        self.local_gesture(42, 8)
        self.gesture(2, 14)
        self.step()
        self.assertEqual(self.actions, [('start', 8)])

    def test_local_death_notifies_once(self):
        self.step(True)
        self.me['dead'] = True
        self.step()
        self.step()
        self.assertEqual(self.chat.count(('EmoteMirror', 'Stopped mirroring')), 1)

    def test_unconfirmed_request_expires_before_manual_emote(self):
        self.delay_start = True
        self.gesture(1, 3)
        self.step(True)
        self.now += 0.3
        self.local_gesture(80, 3)
        self.step()
        self.leader['motion'] = None
        self.step()
        self.assertEqual(self.actions, [('start', 3)])

    def test_toggle_unlocks_if_mordhau_ignores_cancel(self):
        self.delay_cancel = True
        self.gesture(5, 2)
        self.step(True)
        self.step()
        self.step(True)
        for _ in range(30):
            self.step()
        self.assertFalse(self.values['Following'])
        self.assertEqual(self.actions, [('start', 2), ('stop',), ('stop',)])

    def test_cancel_retries_once_for_same_motion_only(self):
        self.delay_cancel = True
        self.gesture(1, 3)
        self.step(True)
        self.leader['motion'] = None
        for _ in range(60):
            self.step()
        self.assertEqual(self.actions, [('start', 3), ('stop',), ('stop',)])

    def test_input_probe_and_startup_are_not_repeated(self):
        for _ in range(60):
            self.step('RightShift')
        self.assertEqual(self.traces.count(f'[EmoteMirror {build.VERSION}] Tick level=TestMap'), 1)
        self.assertEqual(self.traces.count(f'[EmoteMirror {build.VERSION}] Right Shift detected'), 1)
        self.assertFalse(self.actions)
        self.step(True)
        self.gesture(5, 3)
        self.step('RightShift')
        self.assertIn(f'[EmoteMirror {build.VERSION}] Probe remote MotionParam0=3', self.traces)
        self.assertIn(f'[EmoteMirror {build.VERSION}] Local MotionParam0=3', self.traces)
        self.assertTrue(self.values['Following'])

    def test_hud_diagnostic(self):
        self.panel = None
        self.step(True)
        self.assertIn(f'[EmoteMirror {build.VERSION}] TargetInfo missing', self.traces)
        self.assertFalse(self.actions)

    def test_follow_switch_repeat_stop(self):
        self.step(True)
        self.gesture(5, 3)
        self.step()
        self.step()
        self.gesture(6, 3)
        self.step()
        self.gesture(7, 9)
        self.step()
        self.leader['motion'] = None
        self.step()
        self.step()
        self.assertEqual(self.actions, [('start', 3), ('start', 3), ('start', 9), ('stop',)])

    def test_user_takes_over(self):
        self.gesture(1, 2)
        self.step(True)
        self.me['net']['Id'] += 1
        self.step()
        self.step(True)
        self.step()
        self.assertEqual(self.actions, [('start', 2)])

    def test_restrictions(self):
        self.gesture(1, 2)
        self.official = True
        self.step(True)
        self.official = False
        self.gs['bDisableClientMods'] = True
        self.step()
        self.step(True)
        self.assertFalse(self.actions)
        self.assertIn(f'[EmoteMirror {build.VERSION}] Official server', self.traces)
        self.assertIn(f'[EmoteMirror {build.VERSION}] Server disabled client mods', self.traces)
        self.assertFalse(self.chat)

    def test_follow_and_probe_without_server_classification(self):
        self.assertNotIn(b'IsCommunityServer', build.widget()[build.WIDGET + '.uasset'])
        self.gesture(9, 4)
        self.step(True)
        self.step('RightShift')
        self.assertEqual(self.actions, [('start', 4)])
        self.assertIn(f'[EmoteMirror {build.VERSION}] Probe remote MotionParam0=4', self.traces)
        self.assertTrue(self.values['Following'])

    def test_no_player_and_target_death(self):
        self.panel['isPlayer'] = False
        self.gesture(1, 2)
        self.step(True)
        self.assertFalse(self.actions)
        self.panel['isPlayer'] = True
        self.step()
        self.step(True)
        self.leader['dead'] = True
        self.step()
        self.assertEqual(self.actions, [('start', 2), ('stop',)])
        self.assertFalse(self.values['Following'])

    def test_yield_and_jester_start_switch_and_stop(self):
        self.step(True)
        for seq, emote in enumerate((15, 17, 35), 1):
            self.gesture(seq, emote)
            self.leader['motion'].update(bDropLeftHand=True, bDropRightHand=emote != 35)
            self.step()
            self.step()
        self.leader['motion'] = None
        self.step()
        self.assertEqual(self.actions, [('start', 15), ('start', 17), ('start', 35), ('stop',)])

    def test_manual_action_is_not_cancelled(self):
        self.step(True)
        self.gesture(10, 4)
        self.step()
        self.me['motion'] = {'type': 'OtherMotion'}
        self.leader['motion'] = None
        self.step()
        self.assertEqual(self.actions, [('start', 4)])

    def test_toggle_cancels_only_once(self):
        self.gesture(5, 3)
        self.step(True)
        self.step(True)
        self.assertTrue(self.values['Following'])
        self.step()
        self.step(True)
        self.step()
        self.assertEqual(self.actions, [('start', 3), ('stop',)])
        self.assertFalse(self.values['Following'])
