// =============================================================================
// URTC-SMART-RACK Firmware - Longest pre-heat without a tool swap: preheat_limit.h
// Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
// GPL-3.0-or-later - see LICENSE
// =============================================================================
// A pre-heat exists to have a tool hot when the swap happens. If the swap never comes (the
// host crashed in a state that keeps sending the same target, an operation was cancelled and
// nobody switched the heater off) a live link must not keep the heater on for ever: the
// watchdog only catches a DEAD link. This module bounds how long a slot may stay heated
// without its tool being swapped.
//
// The rules, per slot:
//   * the clock starts when the target goes from 0 to something above 0;
//   * repeating or changing the target does NOT restart it: the host cannot extend a
//     pre-heat by resending it;
//   * when the limit is reached the target goes to 0 and the slot is latched: further
//     targets above 0 are refused until the host sends a target of 0 (an explicit
//     acknowledgement) or the tool in the slot changes (the swap);
//   * a target of 0 from the host, an emptied slot or another tool in the slot end the
//     pre-heat (and clear the latch);
//   * a lost link (or any other safe state the host did not ask for) switches the heater off
//     but does NOT restart the clock: a link that drops and comes back must not give every
//     pre-heat a new budget. The clock is forgotten once the slot has stayed cold for
//     RACK_PREHEAT_FORGET_MS (60 s);
//   * with a minimum cooling time (RACK_PREHEAT_REARM_MS, 0 = none, as before) a pre-heat that
//     the host ended with a target of 0 cannot be started again for the same tool until that
//     time has passed: switching 0 and a target on and off would otherwise give every cycle a
//     new full budget. The refusal is the same as the one of the latch (the command is not
//     applied); another tool in the slot is not held back.
//
// Configuration: the limit is a run-time value given to preheat_limit_init(). The default is
// RACK_PREHEAT_MAX_MS (10 minutes), which a build can change with -DRACK_PREHEAT_MAX_MS=...;
// PREHEAT_LIMIT_OFF disables the limit (the heater is then bounded by the link watchdog and
// by the per-tool ceilings only). Pure logic against a caller-supplied millisecond clock.
#ifndef PREHEAT_LIMIT_H
#define PREHEAT_LIMIT_H

#include <stdbool.h>
#include <stdint.h>

#include "link_watchdog.h"
#include "rack_inventory.h"

#ifndef RACK_PREHEAT_MAX_MS
#define RACK_PREHEAT_MAX_MS 600000u // 10 minutes
#endif

#ifndef RACK_PREHEAT_REARM_MS
#define RACK_PREHEAT_REARM_MS 0u // no minimum cooling time: a new pre-heat may start at once (the behaviour before this option)
#endif

#ifndef RACK_PREHEAT_FORGET_MS
#define RACK_PREHEAT_FORGET_MS 60000u // a pre-heat cut without a 0 from the host is forgotten after this long without heat
#endif

// Value of `max_ms` that turns the limit off.
#define PREHEAT_LIMIT_OFF 0xFFFFFFFFu

typedef struct {
    uint32_t max_ms;
    bool running[RACK_INVENTORY_MAX_SLOTS];
    bool expired[RACK_INVENTORY_MAX_SLOTS];
    uint32_t started_ms[RACK_INVENTORY_MAX_SLOTS];
    uint8_t tool_id[RACK_INVENTORY_MAX_SLOTS]; // the tool the running pre-heat belongs to
    uint32_t rearm_ms;                         // the minimum time between the end of a pre-heat and the start of the next one for the same tool (0 = none)
    bool cooling[RACK_INVENTORY_MAX_SLOTS];    // the host ended a pre-heat of `off_tool` at `off_ms`
    uint32_t off_ms[RACK_INVENTORY_MAX_SLOTS];
    uint8_t off_tool[RACK_INVENTORY_MAX_SLOTS];
    bool idle[RACK_INVENTORY_MAX_SLOTS];       // the running pre-heat has no heat at the moment, since `idle_ms`
    uint32_t idle_ms[RACK_INVENTORY_MAX_SLOTS];
} preheat_limit_t;

// A `max_ms` of 0 is replaced by RACK_PREHEAT_MAX_MS (a zero limit would never let a heater
// start); PREHEAT_LIMIT_OFF disables the limit.
void preheat_limit_init(preheat_limit_t *pl, uint32_t max_ms);

// The minimum cooling time after a pre-heat ended by the host (0 = none). Set it after preheat_limit_init().
void preheat_limit_set_rearm(preheat_limit_t *pl, uint32_t rearm_ms);

// May the slot take `target_temp_c` now? Call it before storing a target. A target of 0 is
// always allowed and ends the pre-heat of the slot (clearing the latch). A target above 0 is
// refused (false) while the slot is latched; otherwise it is allowed and, if no pre-heat was
// running, starts the clock.
bool preheat_limit_allow(preheat_limit_t *pl, uint8_t slot, uint8_t tool_id, uint16_t target_temp_c, uint32_t now_ms);

// One pass of the main loop: ends the pre-heat of every slot whose limit is reached (the
// target goes to the safe temperature and the slot is latched), and forgets the pre-heat of a
// slot that was emptied or now holds another tool. While `link_lost` is true the heat is off
// and the clock of a running pre-heat is kept (see above). Returns the number of slots
// switched off by the limit.
uint8_t preheat_limit_tick(preheat_limit_t *pl, rack_inventory_t *inv, bool link_lost, uint32_t now_ms);

// Is the slot latched after reaching the limit?
bool preheat_limit_is_expired(const preheat_limit_t *pl, uint8_t slot);

#endif // PREHEAT_LIMIT_H
