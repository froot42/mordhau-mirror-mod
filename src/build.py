"""Generate the client mod from Python, with no editor or extracted assets."""
import json
import os
from pathlib import Path
import re
import struct

from .ue426 import (BYTE, CORE, ENGINE, GAME, MOD_NAME, NULL, ROOT, SELF, UMG, Event, Expr, Package,
                    context, ints, literal, number, obj, object_type, pak, ptr, seq)

DIST = Path(__file__).resolve().parents[1] / 'dist'
VERSION = os.environ.get('MIRRORMOD_VERSION', 'dev')
MAX_VOICE_ATTEMPTS = 128
LOADER = f'BP_{MOD_NAME}'
WIDGET = f'WBP_{MOD_NAME}'
CLIENT_LINE = f'ClientMods={ROOT}{LOADER}.{LOADER}_C'
ON, OFF = seq(b'\x24\x01'), seq(b'\x24\x00')


def invoke(fn, *args):
    return seq(b'\x1c', ptr(fn), *args, b'\x16')


def cast(cls, value):
    return seq(b'\x2e', ptr(cls), value)


def native(p, cls, name, *args, module=ENGINE):
    return seq(b'\x68', ptr(p.function(p.cls(cls, module), name)), *args, b'\x16')


def trace(event, message, value=None):
    """Mordhau's local console and game log work independently of the chat HUD."""
    text = literal(f'[{MOD_NAME} {VERSION}] ' + message)
    if value is not None:
        text = native(event.p, 'KismetStringLibrary', 'Concat_StrStr', text, value)
    event.emit(native(event.p, 'MordhauUtilityLibrary', 'PrintToConsoleAndLog',
                      text, seq(b'\x28'), module=GAME))


def spawn_widget(event, widget):
    # AutoLoader spawns an actor on the menu map. A viewport widget can follow
    # map changes, recreating itself when the old viewport is torn down.
    p = event.p
    trace(event, event.name)
    library = p.cls('WidgetBlueprintLibrary', UMG)
    create = p.function(library, 'Create')
    user_widget = p.cls('UserWidget', UMG)
    event.locals['Overlay'] = object_type(user_widget)
    event.set('Overlay', context(obj(p.default('WidgetBlueprintLibrary', UMG)),
                                 invoke(create, SELF, obj(widget), NULL)))
    event.jump('failed', native(p, 'KismetSystemLibrary', 'IsValid', event.var('Overlay')))
    event.emit(context(event.var('Overlay'), invoke(p.function(user_widget, 'AddToViewport'), number(0))))
    trace(event, 'AddToViewport returned')
    event.jump('done')
    event.label('failed')
    trace(event, 'Widget creation failed')
    event.finish()


def loader():
    p = Package(LOADER, ['ReceiveBeginPlay'])
    spawn_widget(Event(p, 'ReceiveBeginPlay'), p.bp(ROOT + WIDGET, True))
    return p.finish()


def widget():
    p = Package(WIDGET, ['Destruct', 'Construct', 'Tick'], widget=True)
    spawn_widget(Event(p, 'Destruct'), p.class_id)
    construct = Event(p, 'Construct')
    trace(construct, 'Construct')
    # HitTestInvisible keeps the empty widget out of mouse input.
    construct.emit(seq(b'\x1b', Expr(p.name('SetVisibility'), 12), b'\x24\x03\x16'))
    construct.finish()
    t = Event(p, 'Tick')
    var, put, jump, label = t.var, t.set, t.jump, t.label
    pc = p.cls('MordhauPlayerController', GAME)
    char = p.cls('MordhauCharacter', GAME)
    advanced = p.cls('AdvancedCharacter', GAME)
    character = p.cls('Character')
    vector = p.struct('Vector', CORE)
    motion = p.cls('EmoteMotion', GAME)
    gs = p.cls('MordhauGameState', GAME)
    state = p.cls('PlayerState')
    controller = p.cls('PlayerController')
    hud = p.bp('/Game/Mordhau/Blueprints/BP_MordhauHUD')
    info = p.bp('/Game/Mordhau/UI/BP_TargetInfo', True)
    net = p.struct('NetMotion', GAME)
    p.fields = {'TickSeen': BYTE, 'ControllerReady': BYTE, 'KeyHeld': BYTE, 'ProbeHeld': BYTE,
                'AnnouncedState': object_type(gs),
                'HasController': BYTE, 'VoiceHeld': BYTE, 'VoiceEnabled': BYTE, 'SourceVoice': BYTE,
                'VoiceLeader': object_type(char), 'VoiceFollower': object_type(char),
                'SpawnSeen': BYTE, 'Following': BYTE, 'Leader': object_type(char), 'Follower': object_type(char),
                'JumpArmed': BYTE, 'CrouchSeen': BYTE, 'CrouchOwned': BYTE,
                'Seen': BYTE, 'SourceId': BYTE, 'SourceEmote': BYTE, 'LocalEmote': BYTE,
                'Requested': BYTE, 'LocalId': BYTE, 'Pending': BYTE, 'Owned': BYTE,
                'Retire': BYTE, 'CancelSent': BYTE, 'Retried': BYTE, 'Draining': BYTE,
                'StartUntil': ('Float', 4, 0), 'CancelAfter': ('Float', 4, 0)}
    t.locals.update({n: object_type(c) for n, c in [
        ('RawController', controller), ('PC', pc), ('GS', gs), ('Me', char), ('HudRef', hud), ('Panel', info),
        ('Selected', state), ('Candidate', char), ('Gesture', motion), ('Mine', motion)]})
    t.locals['RemoteNet'] = t.locals['LocalNet'] = ('Struct', 6, net)
    t.locals['LeaderVelocity'] = ('Struct', 12, vector)
    t.locals['ToggleNow'] = t.locals['NewGesture'] = BYTE
    t.locals['ToggleVoice'] = t.locals['PackedVoice'] = t.locals['VoiceCommand'] = BYTE

    def call(target, owner, name, *args):
        return context(var(target), invoke(p.function(owner, name), *args))

    def static(cls, name, *args, module=ENGINE):
        return native(p, cls, name, *args, module=module)

    def read(target, owner, name):
        return context(var(target), seq(b'\x01', p.field(owner, name)))

    def member(local, name):
        return seq(b'\x42', p.field(net, name), var(local))

    def valid(name):
        return static('KismetSystemLibrary', 'IsValid', var(name))

    def equal(left, right):
        return static('KismetMathLibrary', 'EqualEqual_ByteByte', left, right)

    def same(a, b):
        return static('KismetMathLibrary', 'EqualEqual_ObjectObject', var(a), var(b))

    def no(expr):
        return static('KismetMathLibrary', 'Not_PreBool', expr)

    def notify(message):
        trace(t, message)
        value = literal(f'{MOD_NAME} | ' + message)
        t.emit(call('PC', pc, 'ClientMessageBP', value))

    def log_byte(message, value):
        trace(t, message, static('KismetStringLibrary', 'Conv_ByteToString', value))

    def key_down(name):
        key = seq(b'\x2f', ptr(p.struct('Key', '/Script/InputCore')), ints(32),
                  b'\x21', Expr(p.name(name), 12), b'\x30')
        return call('RawController', controller, 'IsInputKeyDown', key)

    def chat_status(text):
        # This is the local HUD function, with FText sender and message.
        # Avoid sending a chat request or logging another player's name.
        message = seq(b'\x1b', Expr(p.name('SendMessageToChatbox'), 12),
                      static('KismetTextLibrary', 'Conv_StringToText', literal(MOD_NAME)),
                      static('KismetTextLibrary', 'Conv_StringToText', text), b'\x16')
        t.emit(context(var('HudRef'), message))

    def local_chat(skip, message):
        put('HudRef', cast(hud, call('PC', controller, 'GetHUD')))
        jump(skip, valid('HudRef'))
        chat_status(literal(message))

    def named_status(prefix):
        chat_status(static('KismetStringLibrary', 'Concat_StrStr', literal(prefix),
                           call('Selected', state, 'GetPlayerName')))

    def poll_key(key, held, pressed):
        put(pressed, OFF)
        jump(key + 'Up', key_down(key))
        jump(key + 'Pressed', equal(var(held), ON))
        jump(key + 'Done')
        label(key + 'Pressed')
        put(held, ON)
        put(pressed, ON)
        trace(t, key + ' detected')
        jump(key + 'Done')
        label(key + 'Up')
        put(held, OFF)
        label(key + 'Done')

    def resolve_target():
        # Both keys can use this tick's crosshair result, but each owns its lock.
        put('HudRef', cast(hud, call('PC', controller, 'GetHUD')))
        jump('noHud', valid('HudRef'))
        put('Panel', read('HudRef', hud, 'TargetInfo'))
        jump('noPanel', valid('Panel'))
        jump('miss', read('Panel', info, 'isPlayer'))
        put('Selected', read('Panel', info, 'LastPlayerState'))
        jump('noSelection', valid('Selected'))
        put('Candidate', cast(char, read('Selected', state, 'PawnPrivate')))
        jump('noCandidate', valid('Candidate'))
        jump('miss', no(same('Candidate', 'Me')))
        jump('miss', no(call('Candidate', advanced, 'GetIsDead')))
        jump('voice')
        for dest, message in [
            ('noHud', 'HUD unavailable'), ('noPanel', 'TargetInfo missing'),
            ('noSelection', 'LastPlayerState missing'), ('noCandidate', 'Target pawn unavailable'),
        ]:
            label(dest)
            trace(t, message)
            jump('miss')
        label('miss')
        put('Candidate', NULL)

    def release_crouch(skip):
        put('CrouchSeen', OFF)
        jump(skip, equal(var('CrouchOwned'), ON))
        put('CrouchOwned', OFF)
        jump(skip, valid('Follower'))
        jump(skip, call('Follower', p.cls('Pawn'), 'IsLocallyControlled'))
        t.emit(call('Follower', char, 'StopCrouching'))
        trace(t, 'StopCrouching')

    def observe_movement():
        # Match a held crouch immediately, even when selecting a new target.
        # Never take ownership of an existing local crouch or a pending one.
        jump('standing', read('Leader', character, 'bIsCrouched'))
        jump('heldCrouch', equal(var('CrouchSeen'), OFF))
        put('CrouchSeen', ON)
        jump('checkJump', no(read('Me', character, 'bIsCrouched')))
        jump('checkJump', no(read('Me', char, 'bWantsCrouch')))
        t.emit(call('Me', char, 'StartCrouching'))
        put('CrouchOwned', ON)
        trace(t, 'StartCrouching')
        jump('checkJump')
        label('heldCrouch')
        # If the player stood up, leave any subsequent manual crouch alone.
        jump('checkJump', equal(var('CrouchOwned'), ON))
        jump('checkJump', no(read('Me', character, 'bIsCrouched')))
        jump('checkJump', no(read('Me', char, 'bWantsCrouch')))
        put('CrouchOwned', OFF)
        jump('checkJump')
        label('standing')
        jump('checkJump', equal(var('CrouchSeen'), ON))
        release_crouch('checkJump')

        # Require a grounded sample from this target. Consume each takeoff
        # once, even if the follower cannot jump or the leader walks off a ledge.
        label('checkJump')
        jump('grounded', call('Leader', advanced, 'IsAirborne'))
        jump('gesture', equal(var('JumpArmed'), ON))
        put('JumpArmed', OFF)
        put('LeaderVelocity', call('Leader', p.cls('Actor'), 'GetVelocity'))
        vertical = seq(b'\x42', p.field(vector, 'Z'), var('LeaderVelocity'))
        jump('gesture', static('KismetMathLibrary', 'Less_FloatFloat',
                               seq(b'\x1e', struct.pack('<f', 0.0)), vertical))
        jump('gesture', no(call('Me', advanced, 'IsAirborne')))
        jump('gesture', call('Me', character, 'CanJump'))
        t.emit(call('Me', char, 'RequestJump'))
        trace(t, 'RequestJump')
        jump('gesture')
        label('grounded')
        put('JumpArmed', ON)

    def match_voice():
        # Voicehau v1.8 checks the audio component synchronously after each
        # request. Only retry a confirmed mismatch from our own request.
        audio = p.cls('AudioComponent')
        param = p.struct('AudioComponentParam')
        integer = ('Int', 4, 0)
        t.locals['VoiceAudio'] = object_type(audio)
        t.locals['VoiceBefore'] = t.locals['VoiceCooldown'] = ('Float', 4, 0)
        for name in ('VoiceAttempts', 'ParamCount', 'ParamIndex', 'PlayedType', 'PlayedVariant', 'WantedVariant'):
            t.locals[name] = integer

        def math(name, *args):
            return static('KismetMathLibrary', name, *args)

        def write_cooldown(value):
            field = p.field(char, 'NextAllowedVoiceCommandTime')
            t.emit(seq(b'\x0f', field, context(var('Me'), seq(b'\x01', field), field), value))

        def log_int(message, name):
            trace(t, message, static('KismetStringLibrary', 'Conv_IntToString', var(name)))

        cooldown = read('Me', char, 'NextAllowedVoiceCommandTime')
        variant = math('Divide_ByteByte', var('PackedVoice'), seq(b'\x24\x10'))
        put('WantedVariant', math('Conv_ByteToInt', variant))
        log_int('Target voice variant=', 'WantedVariant')
        put('VoiceAttempts', number(0))
        label('tryVoice')
        put('VoiceBefore', cooldown)
        put('VoiceAttempts', math('Add_IntInt', var('VoiceAttempts'), number(1)))
        t.emit(call('Me', char, 'RequestVoiceCommand', var('VoiceCommand'), seq(b'\x28')))
        # A refused request can still return the previous audio component.
        jump('voiceRejected', math('Less_FloatFloat', var('VoiceBefore'), cooldown))
        put('VoiceAudio', call('Me', char, 'GetLastVoiceCommand'))
        jump('voiceUnknown', valid('VoiceAudio'))

        params = read('VoiceAudio', audio, 'InstanceParameters')
        length = invoke(p.function(p.cls('KismetArrayLibrary'), 'Array_Length'), params)
        put('ParamCount', context(obj(p.default('KismetArrayLibrary')), length, t.ref('ParamCount')))
        put('ParamIndex', number(0))
        put('PlayedType', number(-1))
        put('PlayedVariant', number(-1))
        label('scanVoice')
        jump('checkVoice', math('Less_IntInt', var('ParamIndex'), var('ParamCount')))
        # EX_ArrayGetByRef lets us inspect the struct without copying it.
        item = seq(b'\x6b', params, var('ParamIndex'))
        key = seq(b'\x42', p.field(param, 'ParamName'), item)
        value = seq(b'\x42', p.field(param, 'IntParam'), item)
        for name, dest in [('Type', 'PlayedType'), ('SubType', 'PlayedVariant')]:
            jump('skip' + name, math('EqualEqual_NameName', key, seq(b'\x21', Expr(p.name(name), 12))))
            put(dest, value)
            label('skip' + name)
        put('ParamIndex', math('Add_IntInt', var('ParamIndex'), number(1)))
        jump('scanVoice')

        label('checkVoice')
        command = math('Conv_ByteToInt', var('VoiceCommand'))
        jump('voiceUnknown', math('EqualEqual_IntInt', var('PlayedType'), command))
        jump('voiceUnknown', math('Less_IntInt', number(-1), var('PlayedVariant')))
        jump('wrongVariant', math('EqualEqual_IntInt', var('PlayedVariant'), var('WantedVariant')))
        log_int('Matched voice variant=', 'PlayedVariant')
        log_int('Voice attempts=', 'VoiceAttempts')
        jump('emotes')

        label('wrongVariant')
        jump('voiceLimit', math('Less_IntInt', var('VoiceAttempts'), number(MAX_VOICE_ATTEMPTS)))
        t.emit(context(var('VoiceAudio'), seq(b'\x1b', Expr(p.name('Stop'), 12), b'\x16')))
        put('VoiceCooldown', cooldown)
        write_cooldown(seq(b'\x1e', struct.pack('<f', 0.0)))
        jump('tryVoice')

        label('voiceRejected')
        jump('voiceSkipped', math('Less_IntInt', number(1), var('VoiceAttempts')))
        write_cooldown(var('VoiceCooldown'))
        label('voiceSkipped')
        trace(t, 'Voice request declined')
        jump('emotes')
        label('voiceUnknown')
        trace(t, 'Voice variant unconfirmed')
        jump('emotes')
        label('voiceLimit')
        log_int('Voice retry limit, keeping variant=', 'PlayedVariant')
        jump('emotes')

    def observe_voice():
        jump('listen', equal(var('ToggleVoice'), ON))
        jump('voiceMiss', valid('Candidate'))
        jump('voiceOff', no(same('Candidate', 'VoiceLeader')))
        put('VoiceLeader', var('Candidate'))
        put('VoiceFollower', var('Me'))
        put('VoiceEnabled', ON)
        # Snapshot on every selection. The replicated byte persists after speech ends.
        put('SourceVoice', read('VoiceLeader', char, 'ReplicatedVoiceCommand'))
        trace(t, 'Voice mirroring enabled')
        named_status('Mirroring voice lines of ')
        jump('emotes')
        label('voiceMiss')
        jump('voiceOff', equal(var('VoiceEnabled'), OFF))
        notify('Aim at a living player with a visible name')
        jump('emotes')

        label('listen')
        jump('emotes', equal(var('VoiceEnabled'), ON))
        jump('voiceOff', valid('VoiceLeader'))
        jump('voiceOff', no(call('VoiceLeader', advanced, 'GetIsDead')))
        put('PackedVoice', read('VoiceLeader', char, 'ReplicatedVoiceCommand'))
        jump('emotes', no(equal(var('PackedVoice'), var('SourceVoice'))))
        put('SourceVoice', var('PackedVoice'))
        # The high nibble selects a variant, the low nibble a menu command (0..14).
        # Compare both above so a new variant of the same command still triggers.
        log_byte('Remote ReplicatedVoiceCommand=', var('PackedVoice'))
        put('VoiceCommand', static('KismetMathLibrary', 'Percent_ByteByte',
                                   var('PackedVoice'), seq(b'\x24\x10')))
        jump('emotes', static('KismetMathLibrary', 'Less_ByteByte', var('VoiceCommand'), seq(b'\x24\x0f')))
        log_byte('RequestVoiceCommand=', var('VoiceCommand'))
        match_voice()

        label('voiceOff')
        put('VoiceEnabled', OFF)
        put('VoiceLeader', NULL)
        put('VoiceFollower', NULL)
        trace(t, 'Voice mirroring disabled')
        local_chat('emotes', 'Stopped mirroring voice lines')

    def deadline(field, seconds):
        duration = seq(b'\x1e', struct.pack('<f', seconds))
        put(field, static('KismetMathLibrary', 'Add_FloatFloat',
                               static('GameplayStatics', 'GetRealTimeSeconds', SELF), duration))

    def before_deadline(field):
        return static('KismetMathLibrary', 'Less_FloatFloat',
                      static('GameplayStatics', 'GetRealTimeSeconds', SELF), var(field))

    def local_motion():
        put('Mine', cast(motion, call('Me', advanced, 'GetMotion')))

    def confirm(prefix, fallback):
        # During a direct switch the old gesture may still be visible.
        # A repeat of the same emote is confirmed only by a new motion ID.
        local_motion()
        jump(fallback, valid('Mine'))
        put('LocalNet', call('Me', char, 'GetCurrentNetMotion'))
        jump(fallback, equal(member('LocalNet', 'MotionParam0'), var('Requested')))
        jump(prefix + 'confirmed', equal(var('Owned'), ON))
        jump(fallback, no(equal(member('LocalNet', 'Id'), var('LocalId'))))
        label(prefix + 'confirmed')
        put('LocalId', member('LocalNet', 'Id'))
        put('LocalEmote', var('Requested'))
        put('Owned', ON)
        put('Pending', OFF)
        put('CancelSent', OFF)
        put('Retried', OFF)
        log_byte('Local MotionParam0=', var('Requested'))

    jump('firstTick', equal(var('TickSeen'), ON))
    jump('controller')
    label('firstTick')
    put('TickSeen', ON)
    trace(t, 'Tick level=', static('GameplayStatics', 'GetCurrentLevelName', SELF, seq(b'\x27')))
    label('controller')
    put('RawController', static('GameplayStatics', 'GetPlayerController', SELF, number(0)))
    jump('noController', valid('RawController'))
    jump('gotController', equal(var('HasController'), ON))
    jump('castController')
    label('gotController')
    put('HasController', ON)
    trace(t, 'Controller=', static('KismetSystemLibrary', 'GetObjectName', var('RawController')))
    label('castController')
    put('PC', cast(pc, var('RawController')))
    jump('lostPC', valid('PC'))
    jump('ready', equal(var('ControllerReady'), ON))
    jump('spawn')
    label('ready')
    put('ControllerReady', ON)
    trace(t, 'Mordhau controller ready')
    label('spawn')
    jump('findCharacter', equal(var('SpawnSeen'), ON))
    jump('input')
    label('findCharacter')
    put('Me', cast(char, static('GameplayStatics', 'GetPlayerCharacter', SELF, number(0))))
    jump('input', valid('Me'))
    put('SpawnSeen', ON)
    trace(t, 'Character level=', static('GameplayStatics', 'GetCurrentLevelName', SELF, seq(b'\x27')))

    label('input')
    # The HUD can arrive after the game state. Remember the match only once
    # the local chat call succeeds, independently of character respawns.
    put('GS', cast(gs, static('GameplayStatics', 'GetGameState', SELF)))
    jump('keys', valid('GS'))
    jump('keys', no(same('GS', 'AnnouncedState')))
    jump('keys', no(read('GS', gs, 'bDisableClientMods')))
    jump('keys', no(static('MordhauUtilityLibrary', 'IsOfficialServer', module=GAME)))
    local_chat('keys', f'{MOD_NAME}: F6 to mirror emotes, F7 for voice lines')
    put('AnnouncedState', var('GS'))

    # Poll the held state because viewport Tick may miss a one-frame press.
    # Right Shift is a local input probe and never toggles following.
    label('keys')
    jump('probeUp', key_down('RightShift'))
    jump('probe', equal(var('ProbeHeld'), ON))
    jump('toggle')
    label('probe')
    put('ProbeHeld', ON)
    notify('Right Shift detected')
    jump('toggle', no(static('MordhauUtilityLibrary', 'IsOfficialServer', module=GAME)))
    jump('toggle', valid('GS'))
    jump('toggle', no(read('GS', gs, 'bDisableClientMods')))
    jump('probeVoice', valid('Leader'))
    put('RemoteNet', call('Leader', char, 'GetCurrentNetMotion'))
    log_byte('Probe remote MotionType=', member('RemoteNet', 'MotionType'))
    log_byte('Probe remote MotionParam0=', member('RemoteNet', 'MotionParam0'))
    label('probeVoice')
    jump('toggle', valid('VoiceLeader'))
    log_byte('Probe remote ReplicatedVoiceCommand=', read('VoiceLeader', char, 'ReplicatedVoiceCommand'))
    jump('toggle')
    label('probeUp')
    put('ProbeHeld', OFF)
    label('toggle')
    poll_key('F6', 'KeyHeld', 'ToggleNow')
    poll_key('F7', 'VoiceHeld', 'ToggleVoice')
    jump('server', equal(var('Following'), OFF))
    jump('server', equal(var('VoiceEnabled'), OFF))
    jump('server', equal(var('ToggleNow'), OFF))
    jump('done', equal(var('ToggleVoice'), ON))
    label('server')
    jump('official', no(static('MordhauUtilityLibrary', 'IsOfficialServer', module=GAME)))
    jump('noState', valid('GS'))
    jump('disabled', no(read('GS', gs, 'bDisableClientMods')))
    put('Me', cast(char, static('GameplayStatics', 'GetPlayerCharacter', SELF, number(0))))
    jump('noPawn', valid('Me'))
    jump('noPawn', no(call('Me', advanced, 'GetIsDead')))
    jump('checkVoicePawn', equal(var('Following'), ON))
    jump('noPawn', same('Me', 'Follower'))
    label('checkVoicePawn')
    jump('selection', equal(var('VoiceEnabled'), ON))
    jump('noPawn', same('Me', 'VoiceFollower'))
    label('selection')
    jump('choose', equal(var('ToggleNow'), OFF))
    jump('voice', equal(var('ToggleVoice'), ON))
    label('choose')
    resolve_target()

    # Voice runs first so emote cancellation, cooldowns and idle exits cannot skip it.
    label('voice')
    observe_voice()
    label('emotes')
    put('NewGesture', OFF)
    jump('continueEmotes', equal(var('ToggleNow'), ON))
    jump('emoteMiss', valid('Candidate'))
    jump('stop', no(same('Candidate', 'Leader')))
    put('Leader', var('Candidate'))
    put('Follower', var('Me'))
    put('Following', ON)
    put('JumpArmed', OFF)
    put('CrouchSeen', var('CrouchOwned'))
    put('Draining', OFF)
    put('Seen', OFF)
    put('Retire', ON)
    trace(t, 'Following')
    jump('emotesOnly', equal(var('VoiceEnabled'), ON))
    named_status('Mirroring emotes of ')
    jump('observe')
    label('emotesOnly')
    named_status('Mirroring ')
    jump('observe')
    label('emoteMiss')
    jump('stop', equal(var('Following'), OFF))
    notify('Aim at a living player with a visible name')
    jump('done')

    label('continueEmotes')
    jump('done', equal(var('Following'), ON))
    jump('reconcile', equal(var('Draining'), OFF))
    label('observe')
    jump('stop', valid('Leader'))
    jump('stop', no(call('Leader', advanced, 'GetIsDead')))
    observe_movement()
    label('gesture')
    put('Gesture', cast(motion, call('Leader', advanced, 'GetMotion')))
    jump('idle', valid('Gesture'))
    put('RemoteNet', call('Leader', char, 'GetCurrentNetMotion'))
    jump('new', equal(var('Seen'), ON))
    jump('new', equal(member('RemoteNet', 'Id'), var('SourceId')))
    jump('new', equal(member('RemoteNet', 'MotionParam0'), var('SourceEmote')))
    jump('reconcile')

    label('new')
    log_byte('Remote MotionParam0=', member('RemoteNet', 'MotionParam0'))
    put('Seen', ON)
    put('SourceId', member('RemoteNet', 'Id'))
    put('SourceEmote', member('RemoteNet', 'MotionParam0'))
    # This is a Tick-local flag. No gesture is saved for later playback.
    put('NewGesture', ON)
    jump('reconcile')

    label('idle')
    jump('reconcile', equal(var('Seen'), ON))
    trace(t, 'Remote gesture ended')
    jump('retire')
    label('stop')
    jump('reconcile', equal(var('Draining'), OFF))
    trace(t, 'Stopped')
    release_crouch('stopFollowing')
    label('stopFollowing')
    put('Draining', ON)
    put('Leader', NULL)
    jump('stopEmotesOnly', equal(var('VoiceEnabled'), ON))
    local_chat('retire', 'Stopped mirroring emotes')
    jump('retire')
    label('stopEmotesOnly')
    local_chat('retire', 'Stopped mirroring')
    label('retire')
    put('Seen', OFF)
    put('Retire', ON)

    label('reconcile')
    jump('checkOwned', equal(var('Pending'), ON))
    jump('expired', before_deadline('StartUntil'))
    confirm('tick', 'checkOwned')
    jump('checkOwned')
    label('expired')
    trace(t, 'Local start not confirmed within 250 ms')
    put('Pending', OFF)

    label('checkOwned')
    jump('next', equal(var('Owned'), ON))
    local_motion()
    jump('released', valid('Mine'))
    put('LocalNet', call('Me', char, 'GetCurrentNetMotion'))
    jump('released', equal(member('LocalNet', 'Id'), var('LocalId')))
    jump('released', equal(member('LocalNet', 'MotionParam0'), var('LocalEmote')))
    # Let Mordhau transition directly from the verified mirrored gesture to the new one.
    jump('replace', equal(var('NewGesture'), OFF))
    jump('waiting', equal(var('Retire'), ON))
    jump('cancelCheck')
    label('waiting')
    jump('cancelCheck', equal(var('CancelSent'), OFF))
    jump('done', equal(var('Pending'), ON))
    jump('switchFailed', before_deadline('CancelAfter'))
    jump('done')
    label('switchFailed')
    trace(t, 'Replacement not observed, cancelling previous mirrored gesture')
    label('cancelCheck')
    jump('cancel', equal(var('CancelSent'), ON))
    jump('retryLimit', equal(var('Retried'), OFF))
    jump('retry', before_deadline('CancelAfter'))
    jump('done')
    label('retryLimit')
    jump('done', equal(var('Draining'), ON))
    jump('clearEmotes')
    label('retry')
    put('Retried', ON)
    trace(t, 'Same local gesture still active after 150 ms')
    label('cancel')
    put('CancelSent', ON)
    deadline('CancelAfter', 0.15)
    trace(t, 'RequestFeint on matching local gesture')
    t.emit(call('Me', char, 'RequestFeint'))
    local_motion()
    jump('released', valid('Mine'))
    jump('done')

    label('released')
    trace(t, 'Local gesture ended or changed')
    put('Owned', OFF)
    put('CancelSent', OFF)
    put('Retried', OFF)
    label('next')
    jump('active', equal(var('Draining'), ON))
    jump('clearEmotes', equal(var('Pending'), ON))
    jump('done')
    label('active')
    jump('done', equal(var('NewGesture'), ON))
    local_motion()
    jump('busy', no(valid('Mine')))
    jump('blocked', call('Me', char, 'CanEmote'))
    jump('start')
    label('replace')
    trace(t, 'Direct replacement')
    deadline('CancelAfter', 0.05)
    label('start')
    put('Retire', OFF)
    put('CancelSent', OFF)
    put('Retried', OFF)
    put('Requested', var('SourceEmote'))
    put('Pending', ON)
    deadline('StartUntil', 0.25)
    trace(t, 'RequestEmote')
    t.emit(call('Me', char, 'RequestEmote', var('Requested')))
    confirm('start', 'done')
    jump('done')

    label('busy')
    trace(t, 'Skipped while manually emoting')
    jump('done')
    label('blocked')
    trace(t, 'Cannot emote now, skipped')
    jump('done')
    for dest, message in [
        ('official', 'Official server'),
        ('noState', 'Game state unavailable'), ('disabled', 'Server disabled client mods'),
        ('noPawn', 'Local character unavailable or changed'),
    ]:
        label(dest)
        notify(message)
        jump('unavailable')
    label('unavailable')
    jump('unavailableEmotes', equal(var('VoiceEnabled'), ON))
    local_chat('unavailableEmotes', 'Stopped mirroring voice lines')
    label('unavailableEmotes')
    jump('clear', equal(var('Following'), ON))
    jump('clear', equal(var('Draining'), OFF))
    local_chat('clear', 'Stopped mirroring')
    jump('clear')
    label('noController')
    put('HasController', OFF)
    label('lostPC')
    jump('clear', equal(var('ControllerReady'), ON))
    trace(t, 'Lost Mordhau controller')
    put('AnnouncedState', NULL)
    put('ControllerReady', OFF)
    put('SpawnSeen', OFF)
    put('KeyHeld', OFF)
    put('ProbeHeld', OFF)
    put('VoiceHeld', OFF)
    label('clear')
    put('VoiceEnabled', OFF)
    put('VoiceLeader', NULL)
    put('VoiceFollower', NULL)
    label('clearEmotes')
    release_crouch('resetEmotes')
    label('resetEmotes')
    for flag in ('Following', 'JumpArmed', 'Owned', 'Seen', 'Pending', 'Retire',
                 'CancelSent', 'Retried', 'Draining'):
        put(flag, OFF)
    put('Leader', NULL)
    put('Follower', NULL)
    t.finish()
    return p.finish()


if __name__ == '__main__':
    if VERSION != 'dev' and not re.fullmatch(r'v[0-9][0-9A-Za-z.+-]*', VERSION):
        raise SystemExit('Expected a version tag such as v1.0.0 or v1.0.0-beta.1')
    DIST.mkdir(exist_ok=True)
    target = DIST / f'{MOD_NAME}.pak'
    target.write_bytes(pak({**loader(), **widget()}))
    manifest = {'version': VERSION, 'client_line': CLIENT_LINE}
    (DIST / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='ascii')
    print(target, VERSION, target.stat().st_size, 'bytes')
    print(CLIENT_LINE)
