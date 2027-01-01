// =============================================================================
// URTC-SMART-RACK Firmware - The pieces of the main loop joined in one context: rack_main_loop.c
// Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
// GPL-3.0-or-later - see LICENSE
// =============================================================================
#include "rack_main_loop.h"

#include "preheat.h"

void rack_main_init(rack_ctx_t *ctx)
{
    rack_inventory_init(&ctx->inventory);
    link_watchdog_init(&ctx->watchdog, LINK_WATCHDOG_DEFAULT_TIMEOUT_MS);
    preheat_limit_init(&ctx->limit, RACK_PREHEAT_MAX_MS);
    rack_rx_init(&ctx->rx, 0u);
    ctx->now_ms = 0u;
    ctx->reject_on_preheat_limit = RACK_REPLY_PREHEAT_LIMIT_ENABLED != 0;
}

void rack_main_set_reject_on_preheat_limit(rack_ctx_t *ctx, bool on)
{
    ctx->reject_on_preheat_limit = on;
}

// Applies the decision and, when the pre-heat limit is what refused the target and the refusal with its own reason is on, turns the reply into that refusal: the host is
// told it was NOT applied (it used to be told "applied" for a target the rack then ignored). Everything else keeps its reply.
static void apply_and_fix_reply(rack_ctx_t *ctx, rack_decision_t *decision)
{
    bool limit_refused = false;
    const bool applied = rack_app_apply_decision_limited_ex(&ctx->inventory, &ctx->limit, decision, ctx->now_ms, &limit_refused);
    if (limit_refused && ctx->reject_on_preheat_limit && decision->reply == RACK_REPLY_APPLIED) {
        decision->reply = RACK_REPLY_PREHEAT_LIMIT;
        decision->acknowledge = 0u;
    }
    // A target for a tool that is not in the rack heats nothing: the host is told so, not "applied". An order to switch off is left as it was.
    if (!applied && !limit_refused && decision->reply == RACK_REPLY_APPLIED && decision->temp_c != preheat_safe_state_temp_c()) {
        decision->reply = RACK_REPLY_TOOL_ABSENT;
        decision->acknowledge = 0u;
    }
}

bool rack_main_set_time(rack_ctx_t *ctx, uint32_t now_ms)
{
    // Modular arithmetic: the 32-bit millisecond counter wraps after about 49.7 days and the clock must go on, while a step back is still refused.
    if ((int32_t)(now_ms - ctx->now_ms) < 0) {
        return false;
    }
    ctx->now_ms = now_ms;
    return true;
}

uint32_t rack_main_poll_serial(rack_ctx_t *ctx, rack_reply_fn reply, void *user)
{
    rack_decision_t decision;
    uint32_t handled = 0u;
    while (rack_rx_poll(&ctx->rx, &ctx->watchdog, ctx->now_ms, &decision)) {
        apply_and_fix_reply(ctx, &decision);
        if (reply != NULL) {
            reply(&decision, false, user);
        }
        handled++;
    }
    return handled;
}

void rack_main_on_can(rack_ctx_t *ctx, uint32_t can_id, const uint8_t *data, uint8_t dlc, rack_reply_fn reply, void *user)
{
    rack_decision_t decision;
    rack_link_decide_can(&ctx->watchdog, can_id, data, dlc, ctx->now_ms, &decision);
    apply_and_fix_reply(ctx, &decision);
    if (reply != NULL) {
        reply(&decision, true, user);
    }
}

bool rack_main_tick(rack_ctx_t *ctx)
{
    return rack_app_tick_limited(&ctx->inventory, &ctx->watchdog, &ctx->limit, ctx->now_ms);
}

bool rack_main_step(rack_ctx_t *ctx, uint32_t now_ms, rack_reply_fn reply, void *user)
{
    (void)rack_main_set_time(ctx, now_ms);
    (void)rack_main_poll_serial(ctx, reply, user);
    return rack_main_tick(ctx);
}
