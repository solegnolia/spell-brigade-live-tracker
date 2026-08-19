"""Read-only live rank monitor for The Spell Brigade.

This reads only the running game's live IL2CPP objects.  It does not use a
save as a baseline and does not scan the process address space.
"""

import argparse
import ctypes
from ctypes import wintypes
import struct
import time

from watch_live_sacrifice import (
    PROCESS_QUERY_INFORMATION,
    PROCESS_VM_READ,
    game_pid,
    kernel32,
    read_bytes,
)


HERO_NAMES = {
    0: "Reginald", 1: "Moon Mage", 2: "Sun Mage", 3: "Kavin",
    4: "Ludwig", 5: "Campanelli", 6: "Hatty", 7: "Wizard King",
    8: "Star Mage", 9: "Aldric", 10: "Maggie", 11: "Bryony",
    12: "Pipwick", 13: "Balthazar", 14: "Knelly",
}

DIFFICULTY_NAMES = {
    0: "Normal",
    1: "Hard",
    2: "Hardcore",
}

# Verified against the installed GameAssembly.dll and global-metadata.dat.
# This is the pointer slot used by Unity.Netcode.NetworkManager.Singleton.
NETWORK_MANAGER_CLASS_SLOT_RVA = 0x4C645D8
# Runtime.dll's method-pointer table.  The entry below is the native body of
# LocalPlayer.GetActiveCurseWizardRankMultiplier in the installed game build.
RUNTIME_CODEGEN_MODULE_RVA = 0x474A6A0
GET_ACTIVE_CURSE_WIZARD_RANK_MULTIPLIER_METHOD = 6748
CHARACTER_RANK_DISPLAY_SET_XP_VALUES_METHOD = 6861
CURSE_WIZARD_RANK_MULTIPLIER_LAMBDA_METHOD = 6774
CURSE_GOLD_GAIN_MULTIPLIER_LAMBDA_METHOD = 6773
RUN_GOLD_CALCULATOR_CALCULATE_METHOD = 10726

psapi = ctypes.WinDLL("psapi", use_last_error=True)
psapi.EnumProcessModulesEx.argtypes = [
    wintypes.HANDLE, ctypes.POINTER(wintypes.HMODULE), wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD), wintypes.DWORD,
]
psapi.EnumProcessModulesEx.restype = wintypes.BOOL
psapi.GetModuleBaseNameW.argtypes = [
    wintypes.HANDLE, wintypes.HMODULE, wintypes.LPWSTR, wintypes.DWORD,
]
psapi.GetModuleBaseNameW.restype = wintypes.DWORD


def gameassembly_base(process):
    modules = (wintypes.HMODULE * 512)()
    needed = wintypes.DWORD()
    if not psapi.EnumProcessModulesEx(
        process, modules, ctypes.sizeof(modules), ctypes.byref(needed), 3
    ):
        raise OSError("Cannot list modules of the game process")
    count = min(len(modules), needed.value // ctypes.sizeof(wintypes.HMODULE))
    for module in modules[:count]:
        name = ctypes.create_unicode_buffer(260)
        if psapi.GetModuleBaseNameW(process, module, name, len(name)):
            if name.value.lower() == "gameassembly.dll":
                return int(module)
    raise RuntimeError("GameAssembly.dll is not loaded")


def u64(process, address):
    data = read_bytes(process, address, 8)
    return struct.unpack("<Q", data)[0] if len(data) == 8 else None


def i32(process, address):
    data = read_bytes(process, address, 4)
    return struct.unpack("<i", data)[0] if len(data) == 4 else None


def f32(process, address):
    data = read_bytes(process, address, 4)
    return struct.unpack("<f", data)[0] if len(data) == 4 else None


def class_name_of_class(process, klass):
    if not klass:
        return None
    name_ptr = u64(process, klass + 0x10)
    if not name_ptr:
        return None
    data = read_bytes(process, name_ptr, 96)
    if not data:
        return None
    return data.split(b"\0", 1)[0].decode("utf-8", "replace")


def class_name(process, instance):
    return class_name_of_class(process, u64(process, instance) if instance else None)


def local_player(process, assembly_base):
    """Follow NetworkManager.Singleton to the game's LocalPlayer component."""
    manager_class = u64(process, assembly_base + NETWORK_MANAGER_CLASS_SLOT_RVA)
    if class_name_of_class(process, manager_class) != "NetworkManager":
        raise RuntimeError("The installed game version does not match this monitor")
    static_fields = u64(process, manager_class + 0xB8)
    manager = u64(process, static_fields + 0x18) if static_fields else None
    if class_name(process, manager) != "NetworkManager":
        return None
    connection_manager = u64(process, manager + 0xD0)
    client = u64(process, connection_manager + 0x50) if connection_manager else None
    player_object = u64(process, client + 0x20) if client else None
    if class_name(process, player_object) != "NetworkObject":
        return None

    # ChildNetworkBehaviours is a List<NetworkBehaviour>, not an array.
    behaviours = u64(process, player_object + 0xD0)
    items = u64(process, behaviours + 0x10) if behaviours else None
    count = i32(process, behaviours + 0x18) if behaviours else None
    if count is None or not 0 < count <= 64:
        return None
    for index in range(count):
        behaviour = u64(process, items + 0x20 + index * 8) if items else None
        if class_name(process, behaviour) == "GameplayPlayerIdentity":
            local = u64(process, behaviour + 0x158)
            if class_name(process, local) == "LocalPlayer":
                return local
    return None


def live_rank_records(process, player):
    """Return {hero_id: (rank, progress, prestige)} from the live dictionary."""
    rank_manager = u64(process, player + 0x40)
    if not rank_manager:
        return None
    # RankProgressPerCharacter is a Dictionary<int, CharacterRankProgress>.
    # Rather than relying on a class-layout offset, select it by the type of
    # every value in its entries.  This keeps the reader narrow and safe.
    for offset in range(0x10, 0x180, 8):
        candidate = u64(process, rank_manager + offset)
        if class_name(process, candidate) != "Dictionary`2":
            continue
        entries = u64(process, candidate + 0x18)
        count = i32(process, candidate + 0x20)
        length = i32(process, entries + 0x18) if entries else None
        if count is None or length is None or not 1 <= count <= length <= 64:
            continue
        result = {}
        valid = True
        for index in range(count):
            entry = entries + 0x20 + index * 24
            hero_id = i32(process, entry + 8)
            value = u64(process, entry + 16)
            if hero_id is None or class_name(process, value) != "CharacterRankProgress":
                valid = False
                break
            raw = read_bytes(process, value + 0x10, 12)
            if len(raw) != 12:
                valid = False
                break
            rank, progress, prestige = struct.unpack("<ifi", raw)
            if not 0 <= hero_id <= 14 or not 1 <= rank <= 99 or not 0 <= progress <= 1:
                valid = False
                break
            result[hero_id] = (rank, progress, prestige)
        if valid and result:
            return result
    return None


def selected_hero_id(process, player):
    """Read LocalPlayer.GetSelectedCharacter (CharacterIndex enum)."""
    hero_id = i32(process, player + 0x70)
    return hero_id if hero_id in HERO_NAMES else None


def active_network_behaviour(process, assembly_base, target_name):
    """Return a named NetworkBehaviour from the currently active game scene."""
    manager_class = u64(process, assembly_base + NETWORK_MANAGER_CLASS_SLOT_RVA)
    static_fields = u64(process, manager_class + 0xB8) if manager_class else None
    network_manager = u64(process, static_fields + 0x18) if static_fields else None
    spawn_manager = u64(process, network_manager + 0x78) if network_manager else None
    spawned = u64(process, spawn_manager + 0x18) if spawn_manager else None
    entries = u64(process, spawned + 0x18) if spawned else None
    count = i32(process, spawned + 0x20) if spawned else None
    length = i32(process, entries + 0x18) if entries else None
    if not entries or count is None or length is None or not 0 < count <= length <= 32768:
        return None
    # Dictionary.Count is not the number of occupied array slots after Unity
    # has despawned objects: its entries array can contain holes.  Long runs
    # create enough holes for RunManager to land past Count, so enumerate the
    # allocated entries array and ignore empty slots instead.
    for index in range(length):
        network_object = u64(process, entries + 0x20 + index * 24 + 16)
        behaviours = u64(process, network_object + 0xD0) if network_object else None
        items = u64(process, behaviours + 0x10) if behaviours else None
        length = i32(process, behaviours + 0x18) if behaviours else None
        if not items or length is None or not 0 < length <= 64:
            continue
        for behaviour_index in range(length):
            behaviour = u64(process, items + 0x20 + behaviour_index * 8)
            if class_name(process, behaviour) == target_name:
                return behaviour
    return None


def live_run_time_seconds(process, assembly_base):
    """Read RunManager.currentRunTimeInSeconds from the active network scene."""
    manager_class = u64(process, assembly_base + NETWORK_MANAGER_CLASS_SLOT_RVA)
    static_fields = u64(process, manager_class + 0xB8) if manager_class else None
    network_manager = u64(process, static_fields + 0x18) if static_fields else None
    spawn_manager = u64(process, network_manager + 0x78) if network_manager else None
    spawned = u64(process, spawn_manager + 0x18) if spawn_manager else None
    entries = u64(process, spawned + 0x18) if spawned else None
    count = i32(process, spawned + 0x20) if spawned else None
    length = i32(process, entries + 0x18) if entries else None
    if not entries or count is None or length is None or not 0 < count <= length <= 32768:
        return None
    values = []
    for index in range(length):
        network_object = u64(process, entries + 0x20 + index * 24 + 16)
        if class_name(process, network_object) != "NetworkObject":
            continue
        behaviours = u64(process, network_object + 0xD0)
        items = u64(process, behaviours + 0x10) if behaviours else None
        length = i32(process, behaviours + 0x18) if behaviours else None
        if not items or length is None or not 0 < length <= 64:
            continue
        for behaviour_index in range(length):
            behaviour = u64(process, items + 0x20 + behaviour_index * 8)
            if class_name(process, behaviour) == "RunManager":
                value = f32(process, behaviour + 0xF8)
                if value is not None and 0 <= value <= 7 * 24 * 60 * 60:
                    values.append(value)
    return max(values) if values else None


def live_difficulty(process, assembly_base):
    """Read RunData.SelectedDifficulty from the active GameplayEndManager."""
    manager_class = u64(process, assembly_base + NETWORK_MANAGER_CLASS_SLOT_RVA)
    static_fields = u64(process, manager_class + 0xB8) if manager_class else None
    network_manager = u64(process, static_fields + 0x18) if static_fields else None
    spawn_manager = u64(process, network_manager + 0x78) if network_manager else None
    spawned = u64(process, spawn_manager + 0x18) if spawn_manager else None
    entries = u64(process, spawned + 0x18) if spawned else None
    count = i32(process, spawned + 0x20) if spawned else None
    length = i32(process, entries + 0x18) if entries else None
    if not entries or count is None or length is None or not 0 < count <= length <= 32768:
        return None
    for index in range(length):
        network_object = u64(process, entries + 0x20 + index * 24 + 16)
        if class_name(process, network_object) != "NetworkObject":
            continue
        behaviours = u64(process, network_object + 0xD0)
        items = u64(process, behaviours + 0x10) if behaviours else None
        length = i32(process, behaviours + 0x18) if behaviours else None
        if not items or length is None or not 0 < length <= 64:
            continue
        for behaviour_index in range(length):
            behaviour = u64(process, items + 0x20 + behaviour_index * 8)
            if class_name(process, behaviour) != "GameplayEndManager":
                continue
            run_data = u64(process, behaviour + 0xE0)
            if class_name(process, run_data) != "RunData":
                continue
            # RunId is a fixed-size value type, so the enum follows it at +0x2C.
            difficulty = DIFFICULTY_NAMES.get(i32(process, run_data + 0x2C))
            if difficulty is not None:
                return difficulty
    return None


def active_curse_wizard_rank_bonus(process, player, assembly_base):
    """Return the live XP bonus used by the game for the local player's curses.

    This reconstructs LocalPlayer.GetActiveCurseWizardRankMultiplier without
    calling into the game.  That getter sums the configured devotion level of
    every active curse, then multiplies it by the configured XP-per-devotion.
    The game's CalculateRankXP then applies ``1 + returned_bonus``.
    """
    table = u64(process, assembly_base + RUNTIME_CODEGEN_MODULE_RVA + 0x10)
    method = u64(process, table + GET_ACTIVE_CURSE_WIZARD_RANK_MULTIPLIER_METHOD * 8) if table else None
    # At +0xD7 the verified getter loads CurseLevelModifierCalculatorRepository
    # through a RIP-relative pointer: mov rax, [rip + displacement].
    instruction = read_bytes(process, method + 0xD7, 7) if method else b""
    if len(instruction) != 7 or instruction[:3] != b"\x48\x8b\x05":
        return None
    displacement = struct.unpack("<i", instruction[3:])[0]
    repository_class = u64(process, method + 0xD7 + 7 + displacement)
    if class_name_of_class(process, repository_class) != "CurseLevelModifierCalculatorRepository":
        return None
    static_fields = u64(process, repository_class + 0xB8)
    calculator = u64(process, static_fields) if static_fields else None
    if class_name(process, calculator) != "CurseLevelModifierCalculator":
        return None
    active_curses = u64(process, player + 0xD8)
    curse_items = u64(process, active_curses + 0x10) if active_curses else None
    curse_count = i32(process, active_curses + 0x18) if active_curses else None
    per_curse = f32(process, calculator + 0x1C)
    if curse_count is None or per_curse is None or not 0 <= curse_count <= 99 or per_curse < 0:
        return None

    # The getter's lambda (LocalPlayer.<CalculateActiveCurseWizardRankMultiplier>
    # b__118_0) obtains CurseConfiguration.GetCurseLevelForStack for each active
    # CurseSelection.  Read the exact same configuration data instead of calling
    # into the game process.
    lambda_method = u64(process, table + CURSE_WIZARD_RANK_MULTIPLIER_LAMBDA_METHOD * 8)
    lambda_code = read_bytes(process, lambda_method, 0x80) if lambda_method else b""
    repo_instruction_offset = lambda_code.find(b"\x48\x8b\x0d", 0x20)
    if repo_instruction_offset < 0 or repo_instruction_offset + 7 > len(lambda_code):
        return None
    displacement = struct.unpack("<i", lambda_code[repo_instruction_offset + 3:repo_instruction_offset + 7])[0]
    curse_repository_class = u64(process, lambda_method + repo_instruction_offset + 7 + displacement)
    if class_name_of_class(process, curse_repository_class) != "CurseConfigurationRepository":
        return None
    curse_static_fields = u64(process, curse_repository_class + 0xB8)
    configurations = u64(process, curse_static_fields) if curse_static_fields else None
    configuration_items = u64(process, configurations + 0x10) if configurations else None
    configuration_count = i32(process, configurations + 0x18) if configurations else None
    if not configuration_items or configuration_count is None or not 1 <= configuration_count <= 32:
        return None
    configurations_by_id = {}
    for index in range(configuration_count):
        configuration = u64(process, configuration_items + 0x20 + index * 8)
        identifier = i32(process, configuration + 0x18) if configuration else None
        if class_name(process, configuration) != "CurseConfiguration" or identifier is None:
            return None
        configurations_by_id[identifier] = configuration

    devotion = 0
    for index in range(curse_count):
        selection = u64(process, curse_items + 0x20 + index * 8) if curse_items else None
        identifier = i32(process, selection + 0x10) if selection else None
        stack = i32(process, selection + 0x14) if selection else None
        configuration = configurations_by_id.get(identifier)
        levels = u64(process, configuration + 0x38) if configuration else None
        level_items = u64(process, levels + 0x10) if levels else None
        level_count = i32(process, levels + 0x18) if levels else None
        if stack is None or not 1 <= stack <= 99 or not level_items or level_count is None:
            return None
        level_value = None
        for level_index in range(level_count):
            level = u64(process, level_items + 0x20 + level_index * 8)
            # +0x14 is the stack number; +0x10 is the devotion level that
            # GetCurseLevelForStack returns to the rank-XP calculation.
            if class_name(process, level) == "CurseStackConfiguration" and i32(process, level + 0x14) == stack:
                level_value = i32(process, level + 0x10)
                break
        if level_value is None:
            return None
        devotion += level_value
    return devotion * per_curse


def active_curse_gold_gain_bonus(process, player, assembly_base):
    """Return the live additive gold bonus from the active devotion setup."""
    table = u64(process, assembly_base + RUNTIME_CODEGEN_MODULE_RVA + 0x10)
    method = u64(process, table + GET_ACTIVE_CURSE_WIZARD_RANK_MULTIPLIER_METHOD * 8) if table else None
    instruction = read_bytes(process, method + 0xD7, 7) if method else b""
    if len(instruction) != 7 or instruction[:3] != b"\x48\x8b\x05":
        return None
    displacement = struct.unpack("<i", instruction[3:])[0]
    repository_class = u64(process, method + 0xD7 + 7 + displacement)
    static_fields = u64(process, repository_class + 0xB8) if repository_class else None
    calculator = u64(process, static_fields) if static_fields else None
    if class_name(process, calculator) != "CurseLevelModifierCalculator":
        return None
    active_curses = u64(process, player + 0xD8)
    curse_items = u64(process, active_curses + 0x10) if active_curses else None
    curse_count = i32(process, active_curses + 0x18) if active_curses else None
    per_curse = f32(process, calculator + 0x20)
    if curse_count is None or per_curse is None or not 0 <= curse_count <= 99 or per_curse < 0:
        return None

    lambda_method = u64(process, table + CURSE_GOLD_GAIN_MULTIPLIER_LAMBDA_METHOD * 8) if table else None
    lambda_code = read_bytes(process, lambda_method, 0x80) if lambda_method else b""
    repo_instruction_offset = lambda_code.find(b"\x48\x8b\x0d", 0x20)
    if repo_instruction_offset < 0 or repo_instruction_offset + 7 > len(lambda_code):
        return None
    displacement = struct.unpack("<i", lambda_code[repo_instruction_offset + 3:repo_instruction_offset + 7])[0]
    curse_repository_class = u64(process, lambda_method + repo_instruction_offset + 7 + displacement)
    curse_static_fields = u64(process, curse_repository_class + 0xB8) if curse_repository_class else None
    configurations = u64(process, curse_static_fields) if curse_static_fields else None
    configuration_items = u64(process, configurations + 0x10) if configurations else None
    configuration_count = i32(process, configurations + 0x18) if configurations else None
    if not configuration_items or configuration_count is None or not 1 <= configuration_count <= 32:
        return None
    configurations_by_id = {}
    for index in range(configuration_count):
        configuration = u64(process, configuration_items + 0x20 + index * 8)
        identifier = i32(process, configuration + 0x18) if configuration else None
        if class_name(process, configuration) != "CurseConfiguration" or identifier is None:
            return None
        configurations_by_id[identifier] = configuration

    devotion = 0
    for index in range(curse_count):
        selection = u64(process, curse_items + 0x20 + index * 8) if curse_items else None
        identifier = i32(process, selection + 0x10) if selection else None
        stack = i32(process, selection + 0x14) if selection else None
        configuration = configurations_by_id.get(identifier)
        levels = u64(process, configuration + 0x38) if configuration else None
        level_items = u64(process, levels + 0x10) if levels else None
        level_count = i32(process, levels + 0x18) if levels else None
        if stack is None or not 1 <= stack <= 99 or not level_items or level_count is None:
            return None
        for level_index in range(level_count):
            level = u64(process, level_items + 0x20 + level_index * 8)
            if class_name(process, level) == "CurseStackConfiguration" and i32(process, level + 0x14) == stack:
                devotion += i32(process, level + 0x10)
                break
        else:
            return None
    return devotion * per_curse


def live_run_gold(process, player, assembly_base, run_seconds, difficulty):
    """Rebuild the game's live run-gold formula without calling into the game."""
    table = u64(process, assembly_base + RUNTIME_CODEGEN_MODULE_RVA + 0x10)
    method = u64(process, table + RUN_GOLD_CALCULATOR_CALCULATE_METHOD * 8) if table else None
    code = read_bytes(process, method, 0x180) if method else b""
    data = None
    start = 0
    while (offset := code.find(b"\x48\x8b\x05", start)) >= 0:
        displacement = struct.unpack("<i", code[offset + 3:offset + 7])[0]
        repository_class = u64(process, method + offset + 7 + displacement)
        if class_name_of_class(process, repository_class) == "RunGoldCalculatorDataRepository":
            static_fields = u64(process, repository_class + 0xB8)
            data = u64(process, static_fields) if static_fields else None
            break
        start = offset + 1
    if class_name(process, data) != "RunGoldCalculatorData":
        return None

    party_levels = active_network_behaviour(process, assembly_base, "PartyLevelManager")
    objectives = active_network_behaviour(process, assembly_base, "ObjectiveDirector")
    level = i32(process, party_levels + 0xA8) if party_levels else None
    completed_objectives = i32(process, objectives + 0x98) if objectives else None
    gold_per_objective = i32(process, data + 0x18)
    gold_per_level = i32(process, data + 0x1C)
    gold_per_minute = i32(process, data + 0x20)
    if None in (level, completed_objectives, gold_per_objective, gold_per_level, gold_per_minute):
        return None
    if not 0 <= level <= 999 or not 0 <= completed_objectives <= 999:
        return None

    difficulty_id = next((key for key, value in DIFFICULTY_NAMES.items() if value == difficulty), None)
    multiplier_map = u64(process, data + 0x28)
    entries = u64(process, multiplier_map + 0x18) if multiplier_map else None
    count = i32(process, multiplier_map + 0x20) if multiplier_map else None
    difficulty_multiplier = None
    for index in range(count or 0):
        entry = entries + 0x20 + index * 16 if entries else None
        if entry and i32(process, entry + 8) == difficulty_id:
            difficulty_multiplier = f32(process, entry + 12)
            break
    gold_bonus = active_curse_gold_gain_bonus(process, player, assembly_base)
    if difficulty_multiplier is None or gold_bonus is None:
        return None
    base_gold = (
        level * gold_per_level
        + completed_objectives * gold_per_objective
        + int(run_seconds // 60) * gold_per_minute
    )
    return int(base_gold * (1.0 + gold_bonus) * difficulty_multiplier)


def rank_display_xp_per_minute(process, assembly_base):
    """Read the conversion used by the game's rank-menu text (currently 31)."""
    table = u64(process, assembly_base + RUNTIME_CODEGEN_MODULE_RVA + 0x10)
    method = u64(process, table + CHARACTER_RANK_DISPLAY_SET_XP_VALUES_METHOD * 8) if table else None
    code = read_bytes(process, method, 0x150) if method else b""
    signature = b"\xf3\x0f\x59\x35"  # mulss xmm6, [RIP + display-XP factor]
    offset = code.find(signature)
    if offset < 0 or offset + 8 > len(code):
        return None
    displacement = struct.unpack("<i", code[offset + 4:offset + 8])[0]
    value = f32(process, method + offset + 8 + displacement)
    return value if value is not None and 0 < value < 10000 else None


def projected_rank(process, player, rank, progress, prestige, run_seconds, curse_bonus, display_xp_per_minute):
    """Exact final rank if the current run is completed at this instant."""
    rank_manager = u64(process, player + 0x40)
    configuration = u64(process, rank_manager + 0x20) if rank_manager else None
    if not configuration:
        return None
    base_minimum = i32(process, configuration + 0x18)
    base_maximum = i32(process, configuration + 0x1C)
    minimum_increment = i32(process, configuration + 0x20)
    maximum_increment = i32(process, configuration + 0x24)
    ranks_per_prestige = i32(process, configuration + 0x28)
    if None in (base_minimum, base_maximum, minimum_increment, maximum_increment, ranks_per_prestige):
        return None
    if not 1 < ranks_per_prestige <= 99:
        return None

    multiplier = 1.0 + curse_bonus
    raw_earned_xp = run_seconds / 60.0 * multiplier
    # CharacterRankProgression.CalculateDiminishingReturnsMultiplier, verified
    # in the installed GameAssembly.dll.  The game does not grant rank XP
    # linearly forever: after 36 effective minutes it applies this curve.
    # This is deliberately kept in rank-minute units, before converting to the
    # XP number displayed by CharacterRankDisplay.
    if raw_earned_xp > 36.0:
        diminishing_multiplier = 0.1 + 0.9 / (1.0 + 0.5 * ((raw_earned_xp - 36.0) / 36.0))
    else:
        diminishing_multiplier = 1.0
    earned_xp = raw_earned_xp * diminishing_multiplier

    def earned_minutes_at(seconds):
        """Rank XP credited by the game at an elapsed run time."""
        raw = seconds / 60.0 * multiplier
        if raw <= 36.0:
            return raw
        reduction = 0.1 + 0.9 / (1.0 + 0.5 * ((raw - 36.0) / 36.0))
        return raw * reduction

    def seconds_for_earned_minutes(target):
        """Invert the game's XP curve for a rank milestone."""
        if target <= 0:
            return 0
        low, high = 0.0, max(run_seconds, 60.0)
        while earned_minutes_at(high) < target:
            high *= 2.0
        for _ in range(48):
            middle = (low + high) / 2.0
            if earned_minutes_at(middle) < target:
                low = middle
            else:
                high = middle
        return round(high)

    pending_minutes = earned_xp
    projected_rank, projected_progress = rank, progress

    def minutes_to_next_rank(level):
        # CharacterRankDisplay.SetXPValues calls CalculateMinutesRequiredForNextRank.
        # That method asks the configuration for (current rank + 1).
        low = base_minimum + prestige * minimum_increment
        high = base_maximum + prestige * maximum_increment
        factor = max(0.0, min(1.0, level / (ranks_per_prestige - 1)))
        return low + (high - low) * factor

    saved_rank_requirement = minutes_to_next_rank(rank)
    saved_display_requirement = round(saved_rank_requirement * display_xp_per_minute)
    saved_display_xp = round(progress * saved_rank_requirement * display_xp_per_minute)
    while pending_minutes > 0 and projected_rank < ranks_per_prestige:
        required = minutes_to_next_rank(projected_rank)
        remaining = required * (1.0 - projected_progress)
        if pending_minutes < remaining:
            projected_progress += pending_minutes / required
            pending_minutes = 0
        else:
            pending_minutes -= remaining
            projected_rank += 1
            projected_progress = 0.0
    current_rank_requirement = minutes_to_next_rank(projected_rank)
    current_rank_xp = projected_progress * current_rank_requirement
    display_current_xp = round(current_rank_xp * display_xp_per_minute)
    display_requirement = round(current_rank_requirement * display_xp_per_minute)
    display_earned_xp = round(earned_xp * display_xp_per_minute)
    # The chart starts at the hero's rank when the run begins; every following
    # point is the cumulative displayed XP needed to cross the next rank.
    milestones = [{"rank": rank, "xp": 0, "seconds": 0}]
    accumulated_minutes = 0.0
    milestone_rank = rank
    milestone_progress = progress
    while milestone_rank < ranks_per_prestige:
        accumulated_minutes += minutes_to_next_rank(milestone_rank) * (1.0 - milestone_progress)
        milestones.append({
            "rank": milestone_rank + 1,
            "xp": round(accumulated_minutes * display_xp_per_minute),
            "seconds": seconds_for_earned_minutes(accumulated_minutes),
        })
        milestone_rank += 1
        milestone_progress = 0.0
    return {
        "run_minutes": round(run_seconds / 60.0, 2),
        "xp_multiplier": round(multiplier, 3),
        "diminishing_multiplier": round(diminishing_multiplier, 6),
        "xp_degradation_percent": round((1.0 - diminishing_multiplier) * 100.0, 6),
        "earned_xp_linear": round(raw_earned_xp * display_xp_per_minute),
        "earned_xp": display_earned_xp,
        "xp_curve": {
            "multiplier": multiplier,
            "display_xp_per_minute": display_xp_per_minute,
        },
        "menu_current_xp": saved_display_xp,
        "menu_rank_requirement": saved_display_requirement,
        "rank": projected_rank,
        "is_max_rank": projected_rank >= ranks_per_prestige,
        "progress": round(projected_progress * 100, 1),
        "current_rank_xp": display_current_xp,
        "current_rank_requirement": display_requirement,
        "xp_to_next_rank": max(0, display_requirement - display_current_xp),
        "reaches_next_rank": projected_rank > rank,
        "rank_milestones": milestones,
    }


def format_row(hero_id, value):
    rank, progress, prestige = value
    return f"{HERO_NAMES[hero_id]}: rank {rank}, {progress * 100:.1f}% to next, prestige {prestige}"


def main():
    parser = argparse.ArgumentParser(description="Read-only live hero-rank monitor")
    parser.add_argument("--interval", type=float, default=0.5, help="seconds between checks")
    parser.add_argument("--once", action="store_true", help="print once and exit")
    parser.add_argument("--log", help="optional UTF-8 log file")
    args = parser.parse_args()

    log = open(args.log, "a", encoding="utf-8") if args.log else None

    def emit(line):
        print(line, flush=True)
        if log:
            print(line, file=log, flush=True)

    pid = game_pid()
    process = kernel32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, pid)
    if not process:
        raise OSError("Could not open the game process for reading")
    try:
        base = gameassembly_base(process)
        emit(f"Connected to game (PID {pid}). Read-only; no memory scan is used.")
        last = None
        announced_wait = False
        while True:
            player = local_player(process, base)
            records = live_rank_records(process, player) if player else None
            hero_id = selected_hero_id(process, player) if player else None
            if not records or hero_id is None or hero_id not in records:
                if args.once:
                    emit("No active hero was found: enter a run and start without --once.")
                    return
                if not announced_wait:
                    emit("Waiting to enter a run…")
                    announced_wait = True
            else:
                current = (hero_id, records[hero_id])
                if current == last:
                    time.sleep(max(args.interval, 0.1))
                    continue
                announced_wait = False
                emit("Active hero: " + format_row(hero_id, records[hero_id]))
                last = current
                if args.once:
                    return
            time.sleep(max(args.interval, 0.1))
    except KeyboardInterrupt:
        emit("Monitor stopped.")
    finally:
        kernel32.CloseHandle(process)
        if log:
            log.close()


if __name__ == "__main__":
    main()
