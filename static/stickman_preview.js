/* stickman_preview.js — Client-side 60fps 2D Studio Canvas Engine (1:1 parity with stickman_rig.py & cartoon_engine.py) */
(function (global) {
  "use strict";

  const INK = "#141724";
  const WHITE = "#f8faff";
  const WHITE_SHADE = "#d4dcec";
  const SHOE_BLACK = "#1a1e2a";

  const ANIM_PRESETS = {
    shock_jump: "Giật mình bật nhảy (Hook)",
    jump_leap: "Nhảy vọt vượt chướng ngại",
    backflip_spin: "Nhảy lộn nhào 360°",
    walk_casual: "Đi bộ sải bước tự nhiên",
    walk_stagger: "Đi bộ lảo đảo kiệt sức",
    walk_sneak: "Đi rón rén lom khom",
    run_fast: "Chạy nước rút tốc độ cao",
    freefall: "Rơi tự do kinh hoàng (Lao xuống)",
    fall_tumble: "Rơi lộn vòng mất kiểm soát",
    trip_fall: "Trượt chân té đập mặt",
    float_panic: "Bay lơ lửng không trọng lực",
    fly_sky: "Bay vút xuyên tầng mây",
    climb_ladder: "Leo trèo bám vách đi lên",
    crawl_ground: "Bò trườn sát mặt đất",
    sit_think: "Ngồi suy tư chống cằm",
    slump_desk: "Gục mặt lên bàn làm việc",
    kneel_plead: "Quỳ gối van xin / suy sụp",
    lie_flat_floor: "Nằm bất động dưới sàn",
    hero_landing: "Tiếp đất siêu anh hùng (3 điểm)",
    pose_arms_crossed: "Pose khoanh tay tự tin",
    pose_victory_v: "Pose giơ tay ăn mừng V",
    kick_attack: "Tung cú đá võ thuật",
    punch_combo: "Tung đấm liên hoàn",
    dodge_lean: "Né đòn ngả người Matrix",
    panic_wave: "Hoảng loạn vẫy tay",
    idea_point: "Phát hiện cú Twist",
    idle_breathe: "Đứng dẫn chuyện tự nhiên",
    hungry_clutch: "Ôm bụng đói cồn cào",
    exhausted_collapse: "Kiệt sức khuỵu gối gục ngã",
    shiver_freeze: "Run rẩy rét buốt đóng băng",
    mind_blown: "Ôm đầu choáng váng nổ não",
    holding_eat: "Cầm đồ ăn ngấu nghiến",
    celebrate_jump: "Bật nhảy giơ tay ăn mừng",
    typing_furious: "Gõ máy tính điên cuồng",
    scroll_phone: "Cầm điện thoại lướt",
    drink_coffee: "Uống cà phê tỉnh táo",
    lift_heavy: "Gồng mình nâng tạ nặng",
    sleep_snore: "Ngủ gật ngáy Zzz",
    read_shock: "Đọc tài liệu sững sờ",
    facepalm: "Vỗ trán bất lực (Facepalm)",
    cry_fountain: "Khóc phun nước mắt hài hước",
    laugh_belly: "Ôm bụng cười ngặt nghẽo",
    rage_stomp: "Tức giận dậm chân bốc khói",
    dizzy_stars: "Choáng váng sao quay đầu",
    faint_flat: "Ngất xỉu ngã thẳng đơ",
    present_explain: "Chỉ tay thuyết trình (Storyteller)",
    swim_tread: "Đạp nước bơi giữa biển/lũ",
    shield_duck: "Giơ tay che đầu né vật rơi",
    make_it_rain: "Tung tiền ăn mừng rực rỡ",
    none: "Ẩn nhân vật",
  };

  const WORLD_THEMES = {
    bedroom_night: "Phòng ngủ ánh trăng",
    living_room: "Phòng khách gia đình",
    kitchen_fridge: "Nhà bếp & Tủ lạnh",
    dining_room: "Phòng ăn bàn trống",
    city_street: "Đại lộ thành phố",
    sky_clouds: "Tầng mây cao",
    outer_space: "Quỹ đạo Trái Đất",
    work_office: "Phòng làm việc số",
    science_lab: "Phòng thí nghiệm AI",
    hospital_room: "Phòng bệnh viện & ICU",
    school_classroom: "Lớp học & Bảng đen",
    bathroom_mirror: "Phòng tắm & Gương soi",
    nature_park: "Công viên cây xanh",
    dramatic_void: "Sân khấu tâm điểm",
    supermarket_pizza: "Siêu thị & Quầy Pizza",
    desert_heat: "Sa mạc nắng gắt",
    underground_bunker: "Hầm trú ẩn bê tông",
    haunted_mansion: "Biệt thự cổ ma ám (Gothic)",
    pitch_black_void: "Bóng tối đèn pin nghẹt thở",
    steampunk_city: "Thành phố hơi nước Steampunk",
  };

  function clamp(v, lo, hi) {
    return v < lo ? lo : v > hi ? hi : v;
  }

  function hexToRgb(hex) {
    const clean = String(hex || "#e8263e").replace("#", "");
    const full = clean.length === 3
      ? clean.split("").map((c) => c + c).join("")
      : clean.padEnd(6, "0").slice(0, 6);
    const n = parseInt(full, 16);
    return {
      r: (n >> 16) & 255,
      g: (n >> 8) & 255,
      b: n & 255,
    };
  }

  function shadeHex(hex, factor) {
    const { r, g, b } = hexToRgb(hex);
    const rr = clamp(Math.round(r * factor), 0, 255);
    const gg = clamp(Math.round(g * factor), 0, 255);
    const bb = clamp(Math.round(b * factor), 0, 255);
    return `rgb(${rr},${gg},${bb})`;
  }

  function tintHex(hex, mix) {
    const { r, g, b } = hexToRgb(hex);
    const rr = clamp(Math.round(r + (255 - r) * mix), 0, 255);
    const gg = clamp(Math.round(g + (255 - g) * mix), 0, 255);
    const bb = clamp(Math.round(b + (255 - b) * mix), 0, 255);
    return `rgb(${rr},${gg},${bb})`;
  }

  // ── 1. POSE ENGINE (14 ACTIVE ACTIONS + NONE) ─────────────────────────────
  // One-shot cycle lengths (seconds), mirroring ANIM_DURATIONS in
  // modules/stickman_rig.py (same decay thresholds: 0.96 / 1.28 / 0.28).
  // Only these anims loop in the actor preview; continuous anims keep
  // absolute time because their pose functions never "die" mid-shot.
  const ANIM_CYCLE_SECONDS = { shock_jump: 0.96, trip_fall: 1.28, hero_landing: 0.28 };
  function animCycleSeconds(anim) {
    return ANIM_CYCLE_SECONDS[anim] || null;
  }

  // Stream C (fix-6) mirror of Python stickman_rig._knee_bend: the
  // knee eases between bent/straight over a swing window instead of
  // snapping at the zero crossing. Keep the two in sync.
  function kneeBend(swing, bent, straight) {
    let u = (swing + 0.35) / 0.7;
    u = u < 0 ? 0 : (u > 1 ? 1 : u);
    const s = u * u * (3 - 2 * u);
    return bent + (straight - bent) * s;
  }

  function computePose(anim, t) {
    let dx = 0;
    let dy = 0;
    let rot = 0;
    let sxMod = 1.0;
    let syMod = 1.0;
    let eyeMode = "normal";
    let browMode = "neutral";
    let mouthMode = "none";
    let fx = null;

    if (t % 2.8 > 2.66) eyeMode = "blink";

    let lSh = 2.15, lEl = 2.35;
    let rSh = 0.99, rEl = 0.79;
    let lHip = 1.72, lKn = 1.65;
    let rHip = 1.42, rKn = 1.49;
    let headTilt = 0;
    let stringSwing = 0;

    if (anim === "shock_jump") {
      eyeMode = "wide";
      browMode = "shocked";
      fx = "shock_lines";
      if (t < 0.24) {
        const p = t / 0.24;
        dy = 26 * p;
        sxMod = 1.0 + 0.14 * p;
        syMod = 1.0 - 0.12 * p;
        lHip = 2.12; lKn = 1.08;
        rHip = 1.02; rKn = 2.06;
        lSh = 2.32; lEl = 2.62;
        rSh = 0.82; rEl = 0.52;
      } else if (t < 0.96) {
        const p = (t - 0.24) / 0.72;
        const arc = Math.sin(p * Math.PI);
        dy = -142 * arc;
        sxMod = 1.0 - 0.08 * arc;
        syMod = 1.0 + 0.10 * arc;
        lSh = -2.35; lEl = -1.12;
        rSh = -0.79; rEl = -2.02;
        lHip = 1.95 + 0.25 * arc; lKn = 1.35;
        rHip = 1.19 - 0.25 * arc; rKn = 1.79;
        headTilt = 0.11 * Math.sin(t * 22);
        stringSwing = -0.65 * Math.cos(p * Math.PI);
      } else {
        const age = t - 0.96;
        const squash = Math.exp(-age * 7.0) * Math.cos(age * 18.0);
        sxMod = 1.0 + 0.11 * squash;
        syMod = 1.0 - 0.10 * squash;
        dx = Math.sin(t * 28) * 3.5 * Math.exp(-age * 0.7);
        dy = Math.abs(Math.sin(age * 5.0)) * -12;
        lSh = -2.25 + 0.14 * Math.sin(t * 10); lEl = -1.05;
        rSh = -0.89 - 0.14 * Math.sin(t * 10); rEl = -2.09;
        stringSwing = 0.25 * Math.sin(t * 14);
      }
    } else if (anim === "float_panic") {
      eyeMode = "wide";
      browMode = "worried";
      fx = "float_sparkles";
      const rise = Math.min(1.0, t / 1.8);
      dy = -42 - 98 * rise + 24 * Math.sin(t * 2.6);
      dx = 34 * Math.sin(t * 1.7);
      rot = 0.32 * Math.sin(t * 2.1);
      lSh = -2.2 + 0.75 * Math.sin(t * 9.5);
      lEl = lSh - 0.55 * Math.cos(t * 9.5);
      rSh = -0.94 - 0.75 * Math.cos(t * 9.5);
      rEl = rSh + 0.55 * Math.sin(t * 9.5);
      lHip = 1.85 + 0.45 * Math.sin(t * 8.0);
      lKn = lHip + 0.35;
      rHip = 1.29 - 0.45 * Math.sin(t * 8.0);
      rKn = rHip - 0.35;
      stringSwing = 0.7 * Math.sin(t * 5.5);
    } else if (anim === "run_fast") {
      browMode = "angry";
      fx = "speed_lines";
      const w = t * 11.8 + 0.78;
      dy = -16 * Math.abs(Math.sin(w));
      dx = 14 * Math.sin(t * 2.5);
      rot = 0.24;
      const swing = Math.sin(w);
      lHip = 1.54 + 0.78 * swing;
      lKn = lHip + kneeBend(swing, 0.85, 0.20);
      rHip = 1.54 - 0.78 * swing;
      rKn = rHip + kneeBend(-swing, 0.85, 0.20);
      lSh = 1.57 - 0.86 * swing;
      lEl = lSh - 0.82;
      rSh = 1.57 + 0.86 * swing;
      rEl = rSh - 0.82;
      stringSwing = -0.55 + 0.3 * Math.sin(w);
    } else if (anim === "trip_fall") {
      if (t < 0.75) {
        browMode = "angry";
        const w = t * 13.0;
        dx = -70 + 95 * (t / 0.75);
        dy = -16 * Math.abs(Math.sin(w));
        rot = 0.2;
        const swing = Math.sin(w);
        lHip = 1.57 + 0.75 * swing; lKn = 1.9;
        rHip = 1.57 - 0.75 * swing; rKn = 1.9;
        lSh = 1.57 - 0.8 * swing; lEl = 1.0;
        rSh = 1.57 + 0.8 * swing; rEl = 1.0;
        stringSwing = -0.45;
      } else if (t < 1.28) {
        const p = (t - 0.75) / 0.53;
        eyeMode = "wide";
        browMode = "shocked";
        dx = 25 + 30 * p;
        dy = -98 * Math.sin(p * Math.PI) + 88 * (p * p);
        rot = 0.2 + p * 1.32;
        lSh = -2.4; lEl = -2.7;
        rSh = -0.7; rEl = -0.4;
        lHip = 0.6; lKn = 0.9;
        rHip = 1.1; rKn = 1.4;
        stringSwing = -0.9;
      } else {
        const age = t - 1.28;
        eyeMode = "dizzy";
        browMode = "worried";
        fx = "impact_dust";
        const bounce = Math.exp(-age * 6.0) * Math.abs(Math.sin(age * 14)) * -24;
        const impSq = Math.exp(-age * 8.0);
        sxMod = 1.0 + 0.16 * impSq;
        syMod = 1.0 - 0.14 * impSq;
        dx = 55;
        dy = 128 + bounce;
        rot = 1.48;
        lSh = -2.1; lEl = -1.6;
        rSh = 0.6; rEl = 1.1;
        lHip = 1.7 + 0.1 * Math.sin(t * 6); lKn = 2.1;
        rHip = 1.4; rKn = 1.8;
      }
    } else if (anim === "panic_wave") {
      eyeMode = "wide";
      browMode = "worried";
      fx = "shock_lines";
      dx = 52 * Math.sin(t * 4.2);
      dy = -15 * Math.abs(Math.sin(t * 8.4));
      rot = 0.12 * Math.cos(t * 4.2);
      lSh = -2.35 + 0.55 * Math.sin(t * 15.0);
      lEl = lSh + 0.35 * Math.cos(t * 15.0);
      rSh = -0.79 - 0.55 * Math.sin(t * 15.0);
      rEl = rSh - 0.35 * Math.cos(t * 15.0);
      const swing = Math.sin(t * 8.4);
      lHip = 1.57 + 0.45 * swing; lKn = 1.75;
      rHip = 1.57 - 0.45 * swing; rKn = 1.75;
      stringSwing = 0.5 * Math.sin(t * 12.0);
    } else if (anim === "fly_sky") {
      eyeMode = "happy";
      browMode = "happy";
      fx = "speed_lines_up";
      dy = -32 - 60 * Math.sin(Math.min(t, 2.5) * 0.9) + 14 * Math.sin(t * 5.0);
      dx = 18 * Math.sin(t * 2.4);
      rot = 0.08 * Math.sin(t * 2.4);
      lSh = 2.2; lEl = 2.7;
      rSh = -1.52; rEl = -1.55;
      lHip = 1.68; lKn = 2.25;
      rHip = 1.48; rKn = 1.55;
      stringSwing = 0.45 + 0.2 * Math.sin(t * 16.0);
    } else if (anim === "freefall") {
      eyeMode = "wide";
      browMode = "shocked";
      mouthMode = "open_shock";
      fx = "speed_lines_fall";
      dx = 22 * Math.sin(t * 3.8);
      dy = 16 * Math.cos(t * 4.5);
      rot = 1.85 + 0.32 * Math.sin(t * 5.8);
      lSh = -2.2 + 0.65 * Math.sin(t * 17.0);
      lEl = lSh + 0.4 * Math.cos(t * 17.0);
      rSh = -0.9 - 0.65 * Math.cos(t * 17.0);
      rEl = rSh - 0.4 * Math.sin(t * 17.0);
      lHip = 1.2 + 0.55 * Math.sin(t * 15.0);
      lKn = lHip + 0.45;
      rHip = 1.9 - 0.55 * Math.cos(t * 15.0);
      rKn = rHip + 0.45;
      stringSwing = -0.85 + 0.35 * Math.sin(t * 22.0);
    } else if (anim === "idea_point") {
      browMode = "happy";
      fx = "idea_bulb";
      dy = -6 * Math.abs(Math.sin(t * 3.0));
      headTilt = -0.08 + 0.05 * Math.sin(t * 3.0);
      lSh = 1.75; lEl = 1.85;
      // Fidelity Round 5: hold the point, don't wave (mirrors Python
      // compute_pose) — level arm, frozen angles, other arm straight down.
      rSh = 0.02;
      rEl = 0.10;
      stringSwing = 0.12 * Math.sin(t * 4.0);
    } else if (anim === "hungry_clutch") {
      eyeMode = "dizzy";
      browMode = "worried";
      fx = "stomach_rumble";
      dx = 3.5 * Math.sin(t * 24.0);
      dy = 12 + 5 * Math.sin(t * 4.5);
      rot = 0.22 + 0.04 * Math.sin(t * 6.0);
      headTilt = 0.14;
      lSh = 1.45; lEl = -0.25 + 0.12 * Math.sin(t * 12);
      rSh = 1.75; rEl = 3.25 - 0.12 * Math.sin(t * 12);
      lHip = 1.85; lKn = 1.55;
      rHip = 1.35; rKn = 1.65;
      stringSwing = 0.18 * Math.sin(t * 10);
    } else if (anim === "exhausted_collapse") {
      eyeMode = "dizzy";
      browMode = "worried";
      fx = "sweat_drop";
      const slump = Math.min(1.0, t / 0.9);
      dy = 58 * slump + 4 * Math.sin(t * 2.2);
      rot = 0.38 * slump;
      headTilt = 0.22 * slump;
      lSh = 1.75; lEl = 1.65;
      rSh = 1.35; rEl = 1.45;
      lHip = 2.35; lKn = 0.72;
      rHip = 0.85; rKn = 2.25;
      stringSwing = 0.05 * Math.sin(t * 2.5);
    } else if (anim === "shiver_freeze") {
      eyeMode = "wide";
      browMode = "worried";
      fx = "ice_crystals";
      dx = 5.5 * Math.sin(t * 44.0);
      dy = 6 + 3 * Math.abs(Math.sin(t * 22.0));
      rot = 0.04 * Math.sin(t * 36.0);
      sxMod = 0.96;
      syMod = 1.02;
      lSh = 1.15; lEl = -0.35 + 0.08 * Math.sin(t * 32);
      rSh = 2.02; rEl = 3.45 - 0.08 * Math.sin(t * 32);
      lHip = 1.62; lKn = 1.72;
      rHip = 1.52; rKn = 1.42;
      stringSwing = 0.35 * Math.sin(t * 28);
    } else if (anim === "mind_blown") {
      eyeMode = "wide";
      browMode = "shocked";
      fx = "mind_bolts";
      dx = 4 * Math.sin(t * 26);
      dy = -8 * Math.abs(Math.sin(t * 5));
      headTilt = -0.14 + 0.09 * Math.sin(t * 16);
      lSh = -2.42 + 0.08 * Math.sin(t * 18); lEl = -0.42;
      rSh = -0.72 - 0.08 * Math.sin(t * 18); rEl = -2.72;
      lHip = 1.82; lKn = 1.65;
      rHip = 1.32; rKn = 1.49;
      stringSwing = 0.4 * Math.sin(t * 14);
    } else if (anim === "holding_eat") {
      eyeMode = "happy";
      browMode = "happy";
      fx = "eat_prop";
      const chew = Math.sin(t * 7.5);
      dy = -4 * Math.abs(chew);
      headTilt = 0.06 * chew;
      lSh = 2.10; lEl = 2.40;
      rSh = 0.35 + 0.25 * chew;
      rEl = -1.75 + 0.35 * chew;
      stringSwing = 0.1 * Math.sin(t * 4);
    } else if (anim === "celebrate_jump") {
      eyeMode = "happy";
      browMode = "happy";
      fx = "confetti_sparks";
      const p = (t % 1.05) / 1.05;
      const arc = Math.sin(p * Math.PI);
      dy = -112 * arc;
      sxMod = 1.0 - 0.08 * arc + 0.08 * (1 - arc);
      syMod = 1.0 + 0.10 * arc - 0.07 * (1 - arc);
      rot = 0.09 * Math.sin(t * 7.0);
      lSh = -2.35 + 0.18 * Math.sin(t * 10); lEl = -2.10;
      rSh = -0.79 - 0.18 * Math.sin(t * 10); rEl = -1.04;
      lHip = 1.88 + 0.22 * arc; lKn = 1.42;
      rHip = 1.26 - 0.22 * arc; rKn = 1.72;
      stringSwing = 0.45 * Math.sin(t * 12);
    } else if (anim === "typing_furious") {
      browMode = "angry"; mouthMode = "grit_angry"; fx = "sweat_drop";
      dy = 10 + 3.5 * Math.sin(t * 20); rot = 0.18; headTilt = 0.14;
      lHip = 1.72; lKn = 1.60; rHip = 1.42; rKn = 1.50;
      lSh = 1.24; lEl = -0.18 + 0.22 * Math.sin(t * 24);
      rSh = 1.08; rEl = -0.18 - 0.22 * Math.sin(t * 24);
    } else if (anim === "scroll_phone") {
      mouthMode = "smile"; headTilt = 0.14 + 0.04 * Math.sin(t * 2.5);
      lSh = 2.08; lEl = 2.35; rSh = 0.92; rEl = -0.55 + 0.12 * Math.sin(t * 7.5);
    } else if (anim === "drink_coffee") {
      const sip = 0.5 + 0.5 * Math.sin(t * 3.6);
      eyeMode = sip > 0.65 ? "happy" : "normal"; browMode = "happy"; mouthMode = "smile";
      headTilt = -0.14 * sip; lSh = 2.05; lEl = 2.40;
      rSh = 0.85 - 0.45 * sip; rEl = -1.45 - 0.55 * sip;
    } else if (anim === "lift_heavy") {
      const strain = 0.5 + 0.5 * Math.sin(t * 5.2);
      eyeMode = "wide"; browMode = "angry"; mouthMode = "grit_angry"; fx = "sweat_drop";
      dy = 16 - 24 * strain; dx = 3.5 * Math.sin(t * 34);
      lSh = -1.85 - 0.45 * strain; lEl = -1.55; rSh = -1.29 + 0.45 * strain; rEl = -1.59;
    } else if (anim === "sleep_snore") {
      eyeMode = "blink"; mouthMode = "snore_o"; fx = "zzz_sleep";
      dy = 18 + 6 * Math.sin(t * 2.2); rot = 0.16 * Math.sin(t * 1.1); headTilt = 0.24;
    } else if (anim === "read_shock") {
      eyeMode = "wide"; browMode = "shocked"; mouthMode = "open_shock"; fx = "shock_lines";
      headTilt = -0.10; lSh = 1.45; lEl = 0.35; rSh = 1.10; rEl = -0.55;
    } else if (anim === "facepalm") {
      eyeMode = "tired"; browMode = "worried"; mouthMode = "sad_arc";
      headTilt = 0.22; dy = 10; rSh = -0.85; rEl = -2.35;
    } else if (anim === "cry_fountain") {
      eyeMode = "tired"; browMode = "worried"; mouthMode = "scream_wide"; fx = "tear_streams";
      dy = 12 + 5 * Math.abs(Math.sin(t * 11)); lSh = -1.65; lEl = -0.45; rSh = -1.49; rEl = -2.69;
    } else if (anim === "laugh_belly") {
      eyeMode = "happy"; browMode = "happy"; mouthMode = "scream_wide";
      dy = -16 * Math.abs(Math.sin(t * 10)); rot = -0.12 + 0.08 * Math.sin(t * 10); headTilt = -0.22;
      lSh = 1.65; lEl = 0.55; rSh = 1.25; rEl = 2.55;
    } else if (anim === "rage_stomp") {
      eyeMode = "wide"; browMode = "angry"; mouthMode = "scream_wide"; fx = "rage_steam";
      const stomp = Math.abs(Math.sin(t * 9)); dy = -26 * stomp; dx = 6 * Math.sin(t * 32);
      lSh = 2.45; lEl = 2.85; rSh = 0.69; rEl = 0.29;
      lHip = 1.85 + 0.35 * stomp; lKn = 1.35; rHip = 1.29 - 0.35 * stomp; rKn = 1.79;
    } else if (anim === "dizzy_stars") {
      eyeMode = "dizzy"; browMode = "worried"; mouthMode = "wavy_scared"; fx = "dizzy_orbit";
      dx = 16 * Math.sin(t * 2.8); rot = 0.18 * Math.sin(t * 2.8); headTilt = 0.22 * Math.cos(t * 3.4);
      lSh = 2.25 + 0.25 * Math.sin(t * 3.5); lEl = 2.55; rSh = 0.89 - 0.25 * Math.cos(t * 3.5); rEl = 0.59;
    } else if (anim === "faint_flat") {
      const p = Math.min(1, t / 0.55);
      eyeMode = "dizzy"; browMode = "worried"; mouthMode = "wavy_scared"; fx = "impact_dust";
      rot = 1.48 * p; dy = 128 * p; dx = 44 * p;
      lSh = 2.5; lEl = 2.7; rSh = 0.6; rEl = 0.4;
    } else if (anim === "present_explain") {
      mouthMode = "talk_pulse"; browMode = "happy";
      dy = 4 * Math.sin(t * 3); headTilt = 0.06 * Math.sin(t * 2.2);
      lSh = 2.08; lEl = 2.38; rSh = -0.35 + 0.18 * Math.sin(t * 5); rEl = -0.45 + 0.20 * Math.cos(t * 5);
    } else if (anim === "swim_tread") {
      eyeMode = "wide"; browMode = "worried"; mouthMode = "open_shock";
      dy = 16 * Math.sin(t * 4.5); rot = 0.12 * Math.sin(t * 3.2);
      lSh = -1.9 + 0.7 * Math.sin(t * 7.5); lEl = lSh - 0.6; rSh = -1.2 - 0.7 * Math.cos(t * 7.5); rEl = rSh + 0.6;
      lHip = 1.7 + 0.4 * Math.sin(t * 9.0); lKn = 1.9; rHip = 1.4 - 0.4 * Math.sin(t * 9.0); rKn = 1.9;
    } else if (anim === "shield_duck") {
      eyeMode = "wide"; browMode = "worried"; mouthMode = "wavy_scared"; fx = "sweat_drop";
      dy = 48; sxMod = 1.12; syMod = 0.88; rot = -0.18;
      lSh = -1.85; lEl = -0.55; rSh = -1.25; rEl = -2.55;
      lHip = 2.15; lKn = 1.02; rHip = 1.00; rKn = 2.12;
    } else if (anim === "make_it_rain") {
      eyeMode = "happy"; browMode = "happy"; mouthMode = "smile"; fx = "confetti_sparks";
      dy = -28 * Math.abs(Math.sin(t * 5.5));
      lSh = -2.1 + 0.3 * Math.sin(t * 8); lEl = -1.8; rSh = -0.7 - 0.5 * Math.sin(t * 10); rEl = -1.2;
    } else if (anim === "walk_casual") {
      browMode = (t % 4.0) < 2.0 ? "happy" : "neutral";
      mouthMode = "talk_pulse";
      const w = t * 5.4 + 0.85, sw = Math.sin(w);
      dy = -7 * Math.abs(sw); rot = 0.09; headTilt = 0.04 * sw;
      lHip = 1.57 + 0.46 * sw; lKn = lHip + kneeBend(sw, 0.52, 0.12);
      rHip = 1.57 - 0.46 * sw; rKn = rHip + kneeBend(-sw, 0.52, 0.12);
      lSh = 1.62 - 0.38 * sw; lEl = lSh - 0.28;
      rSh = 1.52 + 0.38 * sw; rEl = rSh - 0.28;
      stringSwing = 0.12 * sw;
    } else if (anim === "walk_sneak") {
      eyeMode = "wide"; browMode = "worried"; mouthMode = "none";
      const w = t * 4.0 + 0.90, sw = Math.sin(w);
      dy = 26 - 8 * Math.abs(sw); rot = 0.24; headTilt = -0.16 + 0.05 * Math.sin(t * 2.5);
      sxMod = 1.04; syMod = 0.95;
      lHip = 1.32 + 0.54 * sw; lKn = lHip + kneeBend(sw, 0.72, 0.44);
      rHip = 1.32 - 0.54 * sw; rKn = rHip + kneeBend(-sw, 0.72, 0.44);
      lSh = 1.25 - 0.24 * sw; lEl = 0.38;
      rSh = 1.12 + 0.24 * sw; rEl = 0.28;
    } else if (anim === "jump_leap") {
      eyeMode = "wide"; browMode = "happy"; mouthMode = "smile"; fx = "speed_lines";
      const cyc = t % 1.45;
      if (cyc < 0.24) {
        const p = cyc / 0.24;
        dy = 34 * p; sxMod = 1.0 + 0.18 * p; syMod = 1.0 - 0.16 * p; rot = 0.12 * p;
        lHip = 2.15; lKn = 0.95; rHip = 1.00; rKn = 2.18;
        lSh = 2.45; lEl = 2.85; rSh = 0.70; rEl = 0.35;
      } else if (cyc < 1.02) {
        const p = (cyc - 0.24) / 0.78, arc = Math.sin(p * Math.PI);
        dy = -168 * arc; rot = -0.14 * Math.cos(p * Math.PI);
        sxMod = 1.0 - 0.10 * arc; syMod = 1.0 + 0.12 * arc;
        lSh = -2.25; lEl = -1.75; rSh = -0.85; rEl = -1.35;
        lHip = 1.05; lKn = 2.35; rHip = 0.75; rKn = 2.15;
        stringSwing = -0.65;
      } else {
        const p = (cyc - 1.02) / 0.43, sq = Math.exp(-p * 6.5) * Math.cos(p * 15.0);
        dy = 22 * Math.max(0, 1.0 - p * 1.4);
        sxMod = 1.0 + 0.16 * sq; syMod = 1.0 - 0.14 * sq;
        lHip = 1.92; lKn = 1.32; rHip = 1.22; rKn = 1.82;
        lSh = 2.25; lEl = 2.55; rSh = 0.89; rEl = 0.59;
      }
    } else if (anim === "backflip_spin") {
      eyeMode = "wide"; browMode = "happy"; mouthMode = "open_shock"; fx = "speed_lines";
      const cyc = t % 1.55;
      if (cyc < 0.22) {
        const p = cyc / 0.22;
        dy = 36 * p; sxMod = 1.0 + 0.18 * p; syMod = 1.0 - 0.16 * p;
        lHip = 2.20; lKn = 0.90; rHip = 0.95; rKn = 2.22;
        lSh = 2.45; lEl = 2.75; rSh = 0.70; rEl = 0.40;
      } else if (cyc < 1.18) {
        const p = (cyc - 0.22) / 0.96, arc = Math.sin(p * Math.PI);
        dy = -175 * arc; rot = -2.0 * Math.PI * p;
        lSh = -1.9; lEl = -0.5; rSh = -1.2; rEl = -2.6;
        lHip = 0.45; lKn = 2.45; rHip = 0.25; rKn = 2.35;
      } else {
        const p = (cyc - 1.18) / 0.37, sq = Math.exp(-p * 7.0);
        dy = 18 * sq; sxMod = 1.0 + 0.15 * sq; syMod = 1.0 - 0.13 * sq;
        lSh = -2.25; lEl = -1.85; rSh = -0.89; rEl = -1.29;
      }
    } else if (anim === "fall_tumble") {
      eyeMode = "dizzy"; browMode = "shocked"; mouthMode = "scream_wide"; fx = "speed_lines";
      dx = 26 * Math.sin(t * 4.2); dy = 14 * Math.sin(t * 7.5); rot = t * 5.6;
      lSh = -2.3 + 0.9 * Math.sin(t * 14); lEl = lSh - 0.7;
      rSh = -0.8 + 0.9 * Math.cos(t * 14); rEl = rSh + 0.7;
      lHip = 1.9 + 0.65 * Math.sin(t * 13); lKn = lHip + 0.55;
      rHip = 1.2 - 0.65 * Math.cos(t * 13); rKn = rHip - 0.55;
      stringSwing = 0.8 * Math.sin(t * 16);
    } else if (anim === "crawl_ground") {
      eyeMode = "tired"; browMode = "worried"; mouthMode = "grit_angry"; fx = "sweat_drop";
      const w = t * 5.2, sw = Math.sin(w);
      dy = 96 + 4 * Math.abs(sw); dx = 10 * Math.sin(w * 0.5);
      rot = 1.18; headTilt = -0.65;
      lSh = 0.35 + 0.45 * sw; lEl = 1.45; rSh = 0.35 - 0.45 * sw; rEl = 1.45;
      lHip = 2.05 - 0.35 * sw; lKn = 2.85; rHip = 2.05 + 0.35 * sw; rKn = 2.85;
    } else if (anim === "sit_think") {
      eyeMode = "normal"; browMode = "worried"; mouthMode = "none";
      dy = 54 + 2.5 * Math.sin(t * 2.2); rot = 0.08; headTilt = 0.14 + 0.04 * Math.sin(t * 1.6);
      lHip = 0.15; lKn = 1.62; rHip = 0.32; rKn = 1.52;
      lSh = 1.95; lEl = 2.35; rSh = 0.52; rEl = -1.78;
    } else if (anim === "kneel_plead") {
      eyeMode = "tired"; browMode = "worried"; mouthMode = "sad_arc"; fx = "sweat_drop";
      dy = 64 + 3 * Math.sin(t * 7); rot = 0.12 + 0.05 * Math.sin(t * 5); headTilt = -0.18;
      lHip = 1.58; lKn = 3.02; rHip = 1.42; rKn = 2.95;
      lSh = -0.65 + 0.18 * Math.sin(t * 7); lEl = -1.15;
      rSh = -0.45 + 0.18 * Math.sin(t * 7); rEl = -1.35;
    } else if (anim === "hero_landing") {
      eyeMode = "narrow"; browMode = "angry"; mouthMode = "grit_angry"; fx = "shock_lines";
      if (t < 0.28) {
        const p = t / 0.28;
        dy = -140 * (1.0 - p) + 58 * (p * p); rot = 0.15;
        lSh = -2.2; lEl = -1.4; rSh = -0.8; rEl = -0.3;
        lHip = 1.1; lKn = 2.2; rHip = 1.6; rKn = 1.8;
      } else {
        const age = t - 0.28;
        dy = 58 + Math.exp(-age * 7.0) * 14; rot = 0.36; headTilt = -0.24;
        sxMod = 1.12; syMod = 0.90;
        lHip = 0.25; lKn = 1.68; rHip = 1.85; rKn = 2.92;
        lSh = 2.45; lEl = 2.75; rSh = 1.25; rEl = 1.48;
      }
    } else if (anim === "pose_arms_crossed") {
      eyeMode = "narrow"; browMode = "happy"; mouthMode = "smile";
      dy = 3 * Math.sin(t * 2.6); headTilt = 0.06 * Math.sin(t * 2.0);
      lHip = 1.76; lKn = 1.66; rHip = 1.38; rKn = 1.48;
      lSh = 1.78; lEl = 0.15; rSh = 1.36; rEl = 2.98;
    } else if (anim === "pose_victory_v") {
      eyeMode = "happy"; browMode = "happy"; mouthMode = "smile"; fx = "confetti_sparks";
      dy = -10 * Math.abs(Math.sin(t * 3.8)); rot = -0.07; headTilt = -0.14;
      lHip = 1.80; lKn = 1.66; rHip = 1.36; rKn = 1.48;
      lSh = 2.35; lEl = 0.65; rSh = -1.05 + 0.12 * Math.sin(t * 6); rEl = -1.38;
    } else if (anim === "kick_attack") {
      eyeMode = "narrow"; browMode = "angry"; mouthMode = "grit_angry"; fx = "speed_lines";
      const cyc = t % 1.15;
      if (cyc < 0.25) {
        const p = cyc / 0.25;
        rot = -0.12 * p; lHip = 1.74; lKn = 1.68; rHip = 0.55; rKn = 2.35;
        lSh = 1.9; lEl = -0.55; rSh = 1.1; rEl = -0.85;
      } else if (cyc < 0.68) {
        const p = Math.min(1, (cyc - 0.25) / 0.14);
        rot = -0.34 * p; dy = -12 * p; lHip = 1.72; lKn = 1.66;
        rHip = -0.28 * p + 0.55 * (1 - p); rKn = -0.22 * p + 2.35 * (1 - p);
        lSh = 2.05; lEl = -0.65; rSh = 1.15; rEl = -0.75;
      } else {
        const p = (cyc - 0.68) / 0.47;
        rot = -0.34 * (1 - p); lHip = 1.74; lKn = 1.68; rHip = 1.42; rKn = 1.52;
        lSh = 1.9; lEl = -0.55; rSh = 1.1; rEl = -0.85;
      }
    } else if (anim === "punch_combo") {
      eyeMode = "narrow"; browMode = "angry"; mouthMode = "grit_angry"; fx = "speed_lines";
      const alt = Math.sin(t * 11.5);
      dy = 6 + 6 * Math.abs(alt); rot = 0.18 + 0.10 * alt;
      lHip = 1.88; lKn = 1.62; rHip = 1.24; rKn = 1.64;
      if (alt >= 0) { rSh = -0.08; rEl = -0.05; lSh = 2.05; lEl = -0.45; }
      else { lSh = 3.22; lEl = 3.18; rSh = 1.05; rEl = -0.65; }
    } else if (anim === "climb_ladder") {
      browMode = "angry"; mouthMode = "grit_angry";
      const sA = Math.sin(t * 7.2);
      dy = -14 * Math.abs(sA); dx = 6 * sA; rot = 0.06 * sA;
      lSh = -1.65 - 0.45 * sA; lEl = lSh - 0.55;
      rSh = -1.48 + 0.45 * sA; rEl = rSh + 0.55;
      lHip = 1.45 - 0.55 * sA; lKn = lHip + 0.95;
      rHip = 1.68 + 0.55 * sA; rKn = rHip + 0.95;
    } else if (anim === "dodge_lean") {
      eyeMode = "wide"; browMode = "shocked"; mouthMode = "grit_angry"; fx = "speed_lines";
      const lean = 0.5 + 0.5 * Math.sin(t * 4.5);
      dy = 24 * lean; rot = -0.56 * lean; headTilt = 0.24 * lean;
      lHip = 1.98; lKn = 1.38; rHip = 1.15; rKn = 1.72;
      lSh = 2.45; lEl = 2.75; rSh = -0.35; rEl = -0.15;
    } else if (anim === "walk_stagger") {
      eyeMode = "tired"; browMode = "worried"; mouthMode = "wavy_scared"; fx = "sweat_drop";
      const w = t * 3.2 + 0.90, sw = Math.sin(w), sway = Math.sin(t * 1.9);
      dy = 16 + 7 * Math.abs(sw);
      dx = 8 * sway; rot = 0.24 + 0.08 * sway; headTilt = 0.28 + 0.10 * Math.cos(t * 2.2);
      lHip = 1.56 + 0.50 * sw; lKn = lHip + kneeBend(sw, 0.62, 0.22);
      rHip = 1.56 - 0.50 * sw; rKn = rHip + kneeBend(-sw, 0.62, 0.22);
      lSh = 1.48 - 0.30 * sw; lEl = lSh + 0.32;
      rSh = 1.32 + 0.25 * sw; rEl = rSh - 0.28;
    } else if (anim === "slump_desk") {
      eyeMode = "closed_tight"; browMode = "worried"; mouthMode = "sad_arc";
      dy = 48 + 3 * Math.sin(t * 1.8); rot = 0.58; headTilt = 0.42;
      lHip = 0.22; lKn = 1.58; rHip = 0.36; rKn = 1.48;
      lSh = 0.65; lEl = -0.15; rSh = 0.48; rEl = -0.25;
    } else if (anim === "lie_flat_floor") {
      eyeMode = "closed_tight"; browMode = "worried"; mouthMode = "none";
      rot = 1.52; dy = 140; dx = 12;
      lHip = 1.42; lKn = 2.02; rHip = 1.62; rKn = 1.72;
      lSh = 2.55; lEl = 2.75; rSh = 0.42; rEl = 0.25;
    } else {
      // idle_breathe
      mouthMode = "talk_pulse";
      dy = 4 * Math.sin(t * 2.8);
      headTilt = 0.07 * Math.sin(t * 1.9);
      const gesture = Math.sin(t * 3.4);
      lSh = 2.08 + 0.14 * gesture; lEl = 2.35 + 0.2 * gesture;
      rSh = 1.06 - 0.22 * gesture; rEl = 0.55 - 0.25 * gesture;
      stringSwing = 0.08 * Math.sin(t * 2.8);
    }

    // Mirror of the Python tail in compute_pose: "none" is the default that
    // gets upgraded from brow_mode. (!mouthMode never fired: "none" is
    // truthy, so shock/grit mouths never showed in the preview.)
    if (mouthMode === "none") {
      if (browMode === "shocked") mouthMode = "open_shock";
      else if (browMode === "angry") mouthMode = "grit_angry";
      else if (browMode === "worried") mouthMode = "wavy_scared";
      else if (browMode === "happy") mouthMode = "smile";
      else if (anim === "holding_eat") mouthMode = "chew";
      else mouthMode = "none";
    }

    return {
      dx, dy, rot, sxMod, syMod, headTilt, stringSwing,
      lSh, lEl, rSh, rEl, lHip, lKn, rHip, rKn,
      eyeMode, browMode, mouthMode, fx, t,
    };
  }

  // ── 1b. VERB → KEYFRAME DRIVER MIRROR (DRAWPATH-D) ──────────────────────
  // Pure JS port of the director tables + samplers that previously lived
  // only in the Python render path (modules/character_director.py:
  // resolve_verb / director_verb_keyframes / _GESTURE_KEYFRAMES /
  // _BLEND_KEYFRAMES / _GOLDEN_FLIGHT_KEYFRAMES, sampled by
  // modules/stickman_rig.py: _sample_gesture_keyframes /
  // _sample_weight_knots / _clamp_feet_to_ground). The sampler layer
  // works on Python-shaped (snake_case) pose dicts so probe parity
  // against the Python functions is exact; computeVerbPose converts
  // to/from the camelCase pose computePose returns. Nothing here
  // reads narration: the only staging inputs are an action_description
  // / visual_action line or a shot_spec.character.action verb, exactly
  // as in render_unified_2d_frame. Unknown / gap verbs yield
  // needs_review and never a guessed pose. Fail-safe: computeVerbPose
  // catches any driver error and returns the plain computePose pose.
  // This section deliberately does NOT port resolve_anim_pose's
  // 9-tap filter, frozen-pose breathing, or held-pose rescue: those
  // remain pre-existing JS-vs-Python gaps, and scenes with no driver
  // keep the old preview behaviour byte-identically.
  function hasOwn(obj, key) {
    return Object.prototype.hasOwnProperty.call(obj, key);
  }
  function escapeRegExp(s) {
    return String(s).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  }

  const GENERIC_POSE_ANIMS = ["idle_breathe", "none", ""];
  const VERB_RESOLUTION = {};
  [
    "backflip_spin", "celebrate_jump", "climb_ladder", "crawl_ground",
    "cry_fountain", "dizzy_stars", "dodge_lean", "drink_coffee",
    "exhausted_collapse", "facepalm", "faint_flat", "fall_tumble",
    "float_panic", "fly_sky", "freefall", "hero_landing", "holding_eat",
    "hungry_clutch", "idea_point", "idle_breathe", "jump_leap",
    "kick_attack", "kneel_plead", "laugh_belly", "lie_flat_floor",
    "lift_heavy", "make_it_rain", "mind_blown", "panic_wave",
    "pose_arms_crossed", "pose_victory_v", "present_explain",
    "punch_combo", "rage_stomp", "read_shock", "run_fast",
    "scroll_phone", "shield_duck", "shiver_freeze", "shock_jump",
    "sit_think", "sleep_snore", "slump_desk", "swim_tread", "trip_fall",
    "typing_furious", "walk_casual", "walk_sneak", "walk_stagger",
  ].forEach((preset) => { VERB_RESOLUTION[preset] = [preset, null, "preset", null]; });
  VERB_RESOLUTION.reach = [null, "reach", "family-absolute", null];
  VERB_RESOLUTION.wave = [null, "wave", "family-absolute", null];
  VERB_RESOLUTION.look_up = [null, "look_up", "family-absolute", null];
  VERB_RESOLUTION.look_down = [null, "look_down", "family-absolute", null];
  VERB_RESOLUTION.point = [null, "point", "family-blend", "idea_point"];
  VERB_RESOLUTION.shield = [null, "shield", "family-absolute", "shield_duck"];
  VERB_RESOLUTION.freeze = [null, "freeze", "family-absolute", "shiver_freeze"];
  VERB_RESOLUTION.swim = [null, "swim", "family-blend", "swim_tread"];
  VERB_RESOLUTION.locomotion = [null, "locomotion", "family-blend", "walk_casual"];
  VERB_RESOLUTION.locomotion_fast = [null, "locomotion_fast", "family-blend", "run_fast"];
  VERB_RESOLUTION.walk = ["walk_casual", null, "alias", null];
  VERB_RESOLUTION.run = ["run_fast", null, "alias", null];
  VERB_RESOLUTION.fly = ["fly_sky", null, "alias", null];
  VERB_RESOLUTION.fall = ["freefall", null, "alias", null];
  VERB_RESOLUTION.float = ["float_panic", null, "alias", null];
  VERB_RESOLUTION.sit = ["sit_think", null, "alias", null];
  VERB_RESOLUTION.kneel = ["kneel_plead", null, "alias", null];
  VERB_RESOLUTION.lie = ["lie_flat_floor", null, "alias", null];
  VERB_RESOLUTION.climb = ["climb_ladder", null, "alias", null];
  VERB_RESOLUTION.crawl = ["crawl_ground", null, "alias", null];
  VERB_RESOLUTION.fly_forward_east = ["fly_sky", "locomotion_fast", "golden", null];

  const VERB_GAPS = [
    "violent_impact", "whip_pan_right", "crash_zoom_in", "amber_panic",
    "speed_lines", "impact_shake", "motion_blur_background",
  ];

  function resolveVerb(verb) {
    if (verb == null) {
      return { verb: null, preset: null, family: null, kind: null,
        nearest_preset: null, needs_review: true, reason: "empty verb" };
    }
    const key = String(verb).trim().toLowerCase().replace(/ /g, "_").replace(/-/g, "_");
    if (!key) {
      return { verb: verb, preset: null, family: null, kind: null,
        nearest_preset: null, needs_review: true, reason: "empty verb" };
    }
    if (VERB_GAPS.indexOf(key) !== -1) {
      return { verb: key, preset: null, family: null, kind: null,
        nearest_preset: null, needs_review: true,
        reason: "not an action verb (physics/camera/palette/fx vocabulary)" };
    }
    if (!hasOwn(VERB_RESOLUTION, key)) {
      return { verb: key, preset: null, family: null, kind: null,
        nearest_preset: null, needs_review: true,
        reason: "verb not in the closed verb enum (no preset, no family)" };
    }
    const entry = VERB_RESOLUTION[key];
    return { verb: key, preset: entry[0], family: entry[1], kind: entry[2],
      nearest_preset: entry[3], needs_review: false, reason: "" };
  }

  // (family, cues), precedence order = Python _ACTION_POSE_FAMILIES.
  const ACTION_POSE_FAMILIES = [
    ["reach", ["reach toward", "reach out", "reach for", "reaching",
      "vươn tay", "vươn tới", "chạm tới", "với tay", "đưa tay",
      "chạm vào", "nắm lấy", "grab", "grasp", "touch",
      "stretch", "extend", "reach"]],
    ["wave", ["wave goodbye", "wave as", "waves goodbye", "waving",
      "vẫy tay chào", "vẫy tay", "chào tạm biệt", "wave"]],
    ["point", ["point at", "pointing", "point to", "chỉ tay", "chỉ vào",
      "gesture at", "point"]],
    ["shield", ["shield", "che đầu", "che mặt", "giơ tay che",
      "duck", "dodge", "né", "flinch", "cower"]],
    ["freeze", ["freeze in", "frozen in fear", "stand frozen",
      "đứng sững", "đứng chết trân", "sững người", "đứng hình",
      "tremble", "run rẩy", "shiver", "rùng mình", "freeze",
      "petrified", "paralyzed"]],
    ["look_up", ["look up", "gaze up", "stare up", "ngước lên", "nhìn lên"]],
    ["look_down", ["look down", "gaze down", "stare down", "cúi xuống", "nhìn xuống"]],
    ["swim", ["swim", "tread water", "bơi", "đạp nước"]],
    ["locomotion_fast", ["sprint", "dash", "chạy nhanh", "lao đi", "run", "chạy"]],
    ["locomotion", ["walk", "stroll", "đi bộ", "bước đi"]],
  ];

  function inflectedFirstWord(word) {
    const base = escapeRegExp(word);
    const alts = [base, base + "(?:es|s|ed|d|ing)"];
    if (word.endsWith("e")) alts.push(escapeRegExp(word.slice(0, -1)) + "ing");
    if (word.length >= 2 && "aeiouwxy".indexOf(word[word.length - 1]) === -1 &&
        "aeiou".indexOf(word[word.length - 2]) !== -1) {
      alts.push(base + escapeRegExp(word[word.length - 1]) + "ing");
    }
    return "(?:" + alts.join("|") + ")";
  }
  const _cueReCache = new Map();
  function cueHit(textLow, cue) {
    if (cue.indexOf(" ") !== -1) {
      const sp = cue.indexOf(" ");
      const first = cue.slice(0, sp), rest = cue.slice(sp + 1);
      if (/^[A-Za-z]+$/.test(first)) {
        let re = _cueReCache.get(cue);
        if (!re) {
          re = new RegExp("\\b" + inflectedFirstWord(first) + "\\s+" + escapeRegExp(rest) + "\\b");
          if (_cueReCache.size > 512) _cueReCache.clear();
          _cueReCache.set(cue, re);
        }
        return re.test(textLow);
      }
      return textLow.indexOf(cue) !== -1;
    }
    if (/^[A-Za-z]+$/.test(cue)) {
      let re = _cueReCache.get(cue);
      if (!re) {
        re = new RegExp("\\b" + inflectedFirstWord(cue) + "\\b");
        if (_cueReCache.size > 512) _cueReCache.clear();
        _cueReCache.set(cue, re);
      }
      return re.test(textLow);
    }
    return textLow.indexOf(cue) !== -1;
  }

  function classifyActionFamily(actionText) {
    if (!actionText) return null;
    const textLow = String(actionText).trim().toLowerCase().replace(/\s+/g, " ");
    if (!textLow) return null;
    for (const pair of ACTION_POSE_FAMILIES) {
      const family = pair[0], cues = pair[1];
      for (const cue of cues) {
        if (cueHit(textLow, cue)) return family;
      }
    }
    return null;
  }

  function directorActionPoseFamily(actionText, currentAnim) {
    if (currentAnim != null && GENERIC_POSE_ANIMS.indexOf(String(currentAnim)) === -1) return null;
    return classifyActionFamily(actionText);
  }

  const GESTURE_KEYFRAMES = {
    reach: [
      [0.00, {}],
      [0.42, { l_sh: 0.35, l_el: 0.55, r_sh: 0.15, r_el: 0.55, head_tilt: -0.03, rot: 0.03, dy: 2.0 }],
      [0.70, { l_sh: -0.55, l_el: -0.45, r_sh: -0.55, r_el: -0.45, head_tilt: -0.07, rot: 0.06, dy: 3.0 }],
      [1.00, { l_sh: -1.05, l_el: -1.14, r_sh: -1.05, r_el: -1.14, head_tilt: -0.10, rot: 0.08, dy: 2.0 }],
    ],
    look_down: [
      [0.00, {}],
      [0.45, { head_tilt: 0.22, rot: 0.10, dy: 8.0, l_sh: 2.30, l_el: 2.45, r_sh: 1.15, r_el: 0.65 }],
      [1.00, { head_tilt: 0.34, rot: 0.16, dy: 12.0, l_sh: 2.35, l_el: 2.50, r_sh: 1.20, r_el: 0.70 }],
    ],
    look_up: [
      [0.00, {}],
      [0.45, { head_tilt: -0.22, rot: -0.08, dy: -5.0, l_sh: 1.95, l_el: 2.20, r_sh: 0.80, r_el: 0.45 }],
      [1.00, { head_tilt: -0.34, rot: -0.13, dy: -8.0, l_sh: 1.90, l_el: 2.15, r_sh: 0.75, r_el: 0.40 }],
    ],
    wave: [
      [0.00, {}],
      [0.35, { r_sh: -1.00, r_el: -1.40, l_sh: 2.08, l_el: 2.35, head_tilt: -0.05, dy: 0.0 }],
      [0.55, { r_sh: -1.42, r_el: -1.74, l_sh: 2.08, l_el: 2.35, head_tilt: -0.08, dy: -3.0 }],
      [0.75, { r_sh: -0.58, r_el: -1.06, l_sh: 2.08, l_el: 2.35, head_tilt: -0.02, dy: 2.0 }],
      [1.00, { r_sh: -1.10, r_el: -1.50, l_sh: 2.08, l_el: 2.35, head_tilt: -0.06, dy: 0.0 }],
    ],
    shield: [
      [0.00, {}],
      [0.45, { l_sh: -1.85, l_el: -0.55, r_sh: -1.25, r_el: -2.55,
        dy: 48.0, rot: -0.18, sx_mod: 1.12, sy_mod: 0.88,
        l_hip: 2.15, l_kn: 1.02, r_hip: 1.00, r_kn: 2.12,
        eye_mode: "wide", brow_mode: "worried",
        mouth_mode: "wavy_scared", fx: "sweat_drop" }],
      [1.00, { l_sh: -1.85, l_el: -0.55, r_sh: -1.25, r_el: -2.55,
        dy: 54.0, rot: -0.22, sx_mod: 1.12, sy_mod: 0.88,
        l_hip: 2.15, l_kn: 1.02, r_hip: 1.00, r_kn: 2.12,
        head_tilt: 0.05,
        eye_mode: "wide", brow_mode: "worried",
        mouth_mode: "wavy_scared", fx: "sweat_drop" }],
    ],
    freeze: [
      [0.00, {}],
      [0.50, { head_tilt: 0.04, dy: 3.0 }],
      [1.00, { head_tilt: 0.06, dy: 4.0 }],
    ],
  };
  const BLEND_KEYFRAMES = {
    locomotion: [[0.00, 0.0], [0.65, 1.0], [1.00, 1.0]],
    locomotion_fast: [[0.00, 0.0], [0.65, 1.0], [1.00, 1.0]],
    swim: [[0.00, 0.0], [0.65, 1.0], [1.00, 1.0]],
  };
  const BLEND_PRESET = {
    point: "idea_point",
    locomotion: "walk_casual",
    locomotion_fast: "run_fast",
    swim: "swim_tread",
  };

  function directorGestureKeyframes(actionText, currentAnim) {
    if (currentAnim != null && GENERIC_POSE_ANIMS.indexOf(String(currentAnim)) === -1) return null;
    const family = classifyActionFamily(actionText);
    if (!family || !hasOwn(GESTURE_KEYFRAMES, family)) return null;
    return [family, GESTURE_KEYFRAMES[family]];
  }

  const GOLDEN_FLIGHT_KEYFRAMES = [
    [0.00, { l_sh: 1.62, l_el: 1.34, r_sh: 1.52, r_el: 1.24,
      l_hip: 1.57, l_kn: 1.89, r_hip: 1.57, r_kn: 1.89,
      dy: 0.0, rot: 0.09, head_tilt: 0.0,
      eye_mode: "normal", brow_mode: "happy", mouth_mode: "talk_pulse", fx: null }],
    [0.20, { l_sh: -2.35, l_el: -1.12, r_sh: -0.79, r_el: -2.02,
      l_hip: 2.12, l_kn: 1.08, r_hip: 1.02, r_kn: 2.06,
      dy: 26.0, rot: 0.35, head_tilt: 0.11,
      eye_mode: "wide", brow_mode: "shocked", mouth_mode: "open_shock", fx: "shock_lines" }],
    [0.30, { l_sh: 0.05, l_el: 0.15, r_sh: -0.12, r_el: -0.35,
      l_hip: 2.00, l_kn: 1.75, r_hip: 1.10, r_kn: 1.90,
      dy: -22.0, rot: 0.85, head_tilt: 0.0,
      eye_mode: "wide", brow_mode: "shocked", mouth_mode: "open_shock", fx: "speed_lines" }],
    [0.40, { l_sh: 2.20, l_el: 2.70, r_sh: 1.95, r_el: 2.45,
      l_hip: 1.90, l_kn: 2.45, r_hip: 1.20, r_kn: 1.75,
      dy: -70.0, rot: 1.30, head_tilt: -0.10,
      eye_mode: "wide", brow_mode: "shocked", mouth_mode: "open_shock", fx: "speed_lines" }],
    [0.80, { l_sh: 2.20, l_el: 2.70, r_sh: 1.95, r_el: 2.45,
      l_hip: 1.90, l_kn: 2.45, r_hip: 1.20, r_kn: 1.75,
      dy: -70.0, rot: 1.30, head_tilt: -0.10,
      eye_mode: "wide", brow_mode: "shocked", mouth_mode: "open_shock", fx: "speed_lines" }],
    [0.90, { l_sh: 2.10, l_el: 2.60, r_sh: 2.05, r_el: 2.55,
      l_hip: 1.85, l_kn: 2.40, r_hip: 1.25, r_kn: 1.80,
      dy: -58.0, rot: 1.24, head_tilt: -0.06,
      eye_mode: "wide", brow_mode: "shocked", mouth_mode: "open_shock", fx: "speed_lines" }],
    [1.00, { l_sh: 2.30, l_el: 2.80, r_sh: 1.85, r_el: 2.35,
      l_hip: 1.95, l_kn: 2.50, r_hip: 1.15, r_kn: 1.70,
      dy: -64.0, rot: 1.34, head_tilt: -0.12,
      eye_mode: "wide", brow_mode: "shocked", mouth_mode: "open_shock", fx: "speed_lines" }],
  ];

  function directorVerbKeyframes(actionText, currentAnim) {
    if (!actionText) return null;
    const text = String(actionText);
    const low = text.trim().toLowerCase().replace(/\s+/g, " ");
    if (/\bfly_forward_east\b/.test(low) || low.indexOf("fly forward east") !== -1) {
      if (currentAnim == null ||
          GENERIC_POSE_ANIMS.concat(["fly_sky"]).indexOf(String(currentAnim)) !== -1) {
        return ["absolute", "fly_forward_east", GOLDEN_FLIGHT_KEYFRAMES];
      }
      return null;
    }
    if (currentAnim != null && GENERIC_POSE_ANIMS.indexOf(String(currentAnim)) === -1) return null;
    const family = classifyActionFamily(text);
    if (family == null) return null;
    if (hasOwn(GESTURE_KEYFRAMES, family)) return ["absolute", family, GESTURE_KEYFRAMES[family]];
    if (hasOwn(BLEND_KEYFRAMES, family)) return ["blend", BLEND_PRESET[family], BLEND_KEYFRAMES[family]];
    if (family === "point") return ["blend", BLEND_PRESET.point, null];
    return null;
  }

  // Canonical-verb driver: resolveVerb first, then the family tables
  // directly for closed tokens the free-text classifier cannot see
  // ("locomotion", "look_up", "look_down" have no cue that matches
  // the token itself). Preset/alias verbs return null: the preset
  // IS the pose (see resolveEffectiveAnim), never an overlay.
  function driverForCanonicalVerb(verb, currentAnim) {
    const resolved = resolveVerb(verb);
    if (resolved.needs_review) return null;
    if (resolved.kind === "preset" || resolved.kind === "alias") return null;
    if (resolved.kind === "golden") return directorVerbKeyframes(resolved.verb, currentAnim);
    const viaText = directorVerbKeyframes(resolved.verb, currentAnim);
    if (viaText) return viaText;
    if (currentAnim != null && GENERIC_POSE_ANIMS.indexOf(String(currentAnim)) === -1) return null;
    const family = resolved.family;
    if (hasOwn(GESTURE_KEYFRAMES, family)) return ["absolute", family, GESTURE_KEYFRAMES[family]];
    if (hasOwn(BLEND_KEYFRAMES, family)) return ["blend", BLEND_PRESET[family], BLEND_KEYFRAMES[family]];
    if (family === "point") return ["blend", BLEND_PRESET.point, null];
    return null;
  }

  // ── Samplers (stickman_rig.py mirrors, snake_case pose dicts) ───────────
  const MODE_KEYS = ["eye_mode", "brow_mode", "mouth_mode", "fx"];
  const NUMERIC_POSE_KEYS_PY = ["dx", "dy", "rot", "sx_mod", "sy_mod", "head_tilt",
    "string_swing", "l_sh", "l_el", "r_sh", "r_el", "l_hip", "l_kn", "r_hip", "r_kn"];
  const JOINT_KEYS_PY = ["l_sh", "l_el", "r_sh", "r_el", "l_hip", "l_kn", "r_hip", "r_kn"];
  const FULL_ROT_ANIMS = ["freefall", "fall_tumble", "backflip_spin",
    "lie_flat_floor", "faint_flat", "crawl_ground", "fly_sky"];

  function cosineEase(frac) {
    if (frac <= 0.0) return 0.0;
    if (frac >= 1.0) return 1.0;
    return 0.5 - 0.5 * Math.cos(Math.PI * frac);
  }
  function smootherstep01(u) {
    if (u <= 0.0) return 0.0;
    if (u >= 1.0) return 1.0;
    return u * u * u * (u * (u * 6.0 - 15.0) + 10.0);
  }

  function jsPoseToPyPose(pose) {
    return {
      dx: pose.dx, dy: pose.dy, rot: pose.rot,
      sx_mod: pose.sxMod, sy_mod: pose.syMod,
      head_tilt: pose.headTilt, string_swing: pose.stringSwing,
      l_sh: pose.lSh, l_el: pose.lEl, r_sh: pose.rSh, r_el: pose.rEl,
      l_hip: pose.lHip, l_kn: pose.lKn, r_hip: pose.rHip, r_kn: pose.rKn,
      eye_mode: pose.eyeMode, brow_mode: pose.browMode,
      mouth_mode: pose.mouthMode, fx: pose.fx, t: pose.t,
    };
  }
  function pyPoseToJsPose(pose) {
    return {
      dx: pose.dx, dy: pose.dy, rot: pose.rot,
      sxMod: pose.sx_mod, syMod: pose.sy_mod,
      headTilt: pose.head_tilt, stringSwing: pose.string_swing,
      lSh: pose.l_sh, lEl: pose.l_el, rSh: pose.r_sh, rEl: pose.r_el,
      lHip: pose.l_hip, lKn: pose.l_kn, rHip: pose.r_hip, rKn: pose.r_kn,
      eyeMode: pose.eye_mode, browMode: pose.brow_mode,
      mouthMode: pose.mouth_mode, fx: pose.fx, t: pose.t,
    };
  }

  function sampleGestureKeyframes(keyframes, u, base) {
    const out = Object.assign({}, base);
    if (!keyframes || keyframes.length === 0 || u < keyframes[0][0]) return out;
    for (let i = 0; i < keyframes.length - 1; i++) {
      const u0 = keyframes[i][0], d0 = keyframes[i][1];
      const u1 = keyframes[i + 1][0], d1 = keyframes[i + 1][1];
      if (u <= u1 || i === keyframes.length - 2) {
        const frac = u1 <= u0 ? 1.0 : Math.min(1.0, Math.max(0.0, (u - u0) / (u1 - u0)));
        const e = cosineEase(frac);
        const keys = new Set(Object.keys(d0).concat(Object.keys(d1)));
        keys.forEach((key) => {
          if (MODE_KEYS.indexOf(key) !== -1) return;
          let v0;
          if (i === 0) v0 = hasOwn(d0, key) ? d0[key] : base[key];
          else v0 = hasOwn(d0, key) ? d0[key] : d1[key];
          const v1 = hasOwn(d1, key) ? d1[key] : v0;
          if (v0 == null || v1 == null) return;
          out[key] = v0 + (v1 - v0) * e;
        });
        MODE_KEYS.forEach((key) => {
          for (const knot of keyframes) {
            if (knot[0] <= u + 1e-9 && hasOwn(knot[1], key)) out[key] = knot[1][key];
          }
        });
        return out;
      }
    }
    return out;
  }

  function sampleWeightKnots(knots, u) {
    if (!knots || knots.length === 0) return 1.0;
    if (u <= knots[0][0]) return Number(knots[0][1]);
    for (let i = 0; i < knots.length - 1; i++) {
      const u0 = knots[i][0], w0 = knots[i][1];
      const u1 = knots[i + 1][0], w1 = knots[i + 1][1];
      if (u <= u1 || i === knots.length - 2) {
        const frac = u1 <= u0 ? 1.0 : Math.min(1.0, Math.max(0.0, (u - u0) / (u1 - u0)));
        return w0 + (w1 - w0) * cosineEase(frac);
      }
    }
    return Number(knots[knots.length - 1][1]);
  }

  function footLocalYs(pose, anim) {
    const legRot = FULL_ROT_ANIMS.indexOf(String(anim)) !== -1 ? pose.rot : pose.rot * 0.16;
    const sxM = pose.sx_mod == null ? 1.0 : pose.sx_mod;
    const syM = pose.sy_mod == null ? 1.0 : pose.sy_mod;
    const ca = Math.cos(legRot), sa = Math.sin(legRot);
    const hipOff = 21.0;
    const foot = (ox, a1, a2) => {
      const mx = ox + Math.cos(a1) * 82.0;
      const my = 4.0 + Math.sin(a1) * 82.0;
      const ex = mx + Math.cos(a2) * 80.0;
      const ey = my + Math.sin(a2) * 80.0;
      const lx = ex * sxM, ly = ey * syM;
      return lx * sa + ly * ca;
    };
    return [foot(-hipOff, pose.l_hip, pose.l_kn), foot(hipOff, pose.r_hip, pose.r_kn)];
  }

  const _plantedLineCache = new Map();
  function plantedLine(anim) {
    const key = String(anim);
    if (_plantedLineCache.has(key)) return _plantedLineCache.get(key);
    const pose0 = jsPoseToPyPose(computePose(key, 0.0));
    const ref = pose0.dy + Math.max(footLocalYs(pose0, key)[0], footLocalYs(pose0, key)[1]);
    if (_plantedLineCache.size > 256) _plantedLineCache.clear();
    _plantedLineCache.set(key, ref);
    return ref;
  }

  function clampFeetToGround(pose, anim, ref, tol) {
    const tolerance = tol == null ? 6.0 : tol;
    const out = Object.assign({}, pose);
    const ys = footLocalYs(pose, anim);
    const lower = pose.dy + Math.max(ys[0], ys[1]);
    if (lower < ref - tolerance) out.dy = pose.dy + (ref - lower);
    else if (lower > ref + tolerance) out.dy = pose.dy - (lower - ref);
    return out;
  }

  function clampPose(pose) {
    const out = Object.assign({}, pose);
    out.dx = Math.max(-200.0, Math.min(200.0, pose.dx));
    out.dy = Math.max(-200.0, Math.min(200.0, pose.dy));
    out.rot = Math.max(-1.6, Math.min(1.6, pose.rot));
    out.head_tilt = Math.max(-0.6, Math.min(0.6, pose.head_tilt));
    JOINT_KEYS_PY.forEach((key) => {
      out[key] = Math.max(-3.5, Math.min(3.5, pose[key]));
    });
    return out;
  }

  // Driver branches of _apply_shot_pose_keyframes /
  // _apply_action_family_pose, over a raw computePose base. Rig gates
  // included: golden only on fly_sky, family drivers only on a
  // generic current anim. Returns the base unchanged when no driver
  // applies (held-rescue / legacy fallbacks are NOT reimplemented).
  function applyDriverPose(base, driver, currentAnim, t, dur) {
    if (!driver) return base;
    if (!currentAnim || String(currentAnim) === "none") return base;
    if (!dur || dur <= 0) return base;
    const kind = driver[0], name = driver[1], knots = driver[2];
    const u = Math.min(1.0, Math.max(0.0, t / dur));
    if (kind === "absolute" && name === "fly_forward_east") {
      if (String(currentAnim) !== "fly_sky") return base;
      const sampled = sampleGestureKeyframes(knots, u, base);
      if (u < 0.40) {
        const walkPose0 = jsPoseToPyPose(computePose("walk_casual", 0.0));
        const ref = walkPose0.dy + Math.max(footLocalYs(walkPose0, "walk_casual")[0], footLocalYs(walkPose0, "walk_casual")[1]);
        const clamped = clampFeetToGround(sampled, currentAnim, ref, 4.0);
        const w = u < 0.30 ? 1.0 : 1.0 - smootherstep01((u - 0.30) / 0.10);
        sampled.dy = sampled.dy + (clamped.dy - sampled.dy) * w;
      }
      return clampPose(sampled);
    }
    if (currentAnim != null && GENERIC_POSE_ANIMS.indexOf(String(currentAnim)) === -1) return base;
    if (kind === "absolute") {
      const sampled = sampleGestureKeyframes(knots, u, base);
      if (name === "freeze") {
        const env = smootherstep01((u - 0.05) / 0.20) * (1.0 - smootherstep01((u - 0.80) / 0.20));
        const wob = Math.sin(t * 10.0);
        sampled.dx = sampled.dx + 2.2 * wob * env;
        sampled.head_tilt = sampled.head_tilt + 0.025 * Math.sin(t * 10.0 + 0.7) * env;
      }
      return clampPose(clampFeetToGround(sampled, currentAnim, plantedLine(currentAnim)));
    }
    if (kind === "blend" && knots != null) {
      const w = sampleWeightKnots(knots, u);
      const tgt = jsPoseToPyPose(computePose(name, t));
      const out = Object.assign({}, base);
      NUMERIC_POSE_KEYS_PY.forEach((key) => {
        out[key] = base[key] + (tgt[key] - base[key]) * w;
      });
      if (w >= 0.5) {
        MODE_KEYS.forEach((key) => { out[key] = tgt[key]; });
      }
      return out;
    }
    if (kind === "blend" && knots == null && name === "idea_point") {
      const tgt = jsPoseToPyPose(computePose("idea_point", t));
      const tgtKeys = {};
      NUMERIC_POSE_KEYS_PY.forEach((key) => { tgtKeys[key] = tgt[key]; });
      const ext1 = { r_sh: -0.20, r_el: -0.14, l_sh: 0.14, l_el: 0.10,
        head_tilt: -0.06, dy: 3.0, rot: 0.06, dx: 8.0 };
      const ext2 = { r_sh: -0.34, r_el: -0.22, l_sh: 0.20, l_el: 0.14,
        head_tilt: -0.08, dy: 4.0, rot: 0.12, dx: 16.0 };
      // Python builds ext knots as tgt + ext per key: ext values ADD
      // to the target pose, they do not overwrite it.
      const extKnot = (ext) => {
        const d = {};
        NUMERIC_POSE_KEYS_PY.forEach((key) => { d[key] = tgtKeys[key] + (ext[key] || 0.0); });
        return d;
      };
      const pointKnots = [
        [0.00, {}],
        [0.45, Object.assign({}, tgtKeys)],
        [0.75, extKnot(ext1)],
        [1.00, extKnot(ext2)],
      ];
      const out = sampleGestureKeyframes(pointKnots, u, base);
      if (u >= 0.40) {
        MODE_KEYS.forEach((key) => { out[key] = tgt[key]; });
      }
      return clampPose(clampFeetToGround(out, currentAnim, plantedLine(currentAnim)));
    }
    return base;
  }

  function computeVerbPose(anim, t, verbCtx) {
    const base = computePose(anim, t);
    try {
      if (!verbCtx || !verbCtx.driver) return base;
      const dur = Number(verbCtx.dur);
      if (!isFinite(dur) || dur <= 0) return base;
      if (!anim || anim === "none") return base;
      const outPy = applyDriverPose(jsPoseToPyPose(base), verbCtx.driver, String(anim), t, dur);
      const out = pyPoseToJsPose(outPy);
      out.t = base.t;
      return out;
    } catch (e) {
      return base;
    }
  }

  // ── Spec-action → effective anim (cartoon_engine.py mirror) ─────────────
  const SPEC_ACTION_TO_ANIM = {
    walk: "walk_casual", run: "run_fast", fly: "fly_sky",
    fall: "freefall", float: "float_panic", sit: "sit_think",
    kneel: "kneel_plead", lie: "lie_flat_floor", swim: "swim_tread",
    climb: "climb_ladder", crawl: "crawl_ground",
  };
  function resolveSpecActionPreset(specAction) {
    if (!specAction || typeof specAction !== "string") return null;
    const key = specAction.trim().toLowerCase();
    if (!key) return null;
    if (hasOwn(SPEC_ACTION_TO_ANIM, key)) return SPEC_ACTION_TO_ANIM[key];
    if (hasOwn(ANIM_PRESETS, key)) return key;
    return null;
  }
  function resolveEffectiveAnim(anim, specAction) {
    if (String(anim) !== "idle_breathe" && String(anim) !== "") return anim;
    const preset = resolveSpecActionPreset(specAction);
    return preset != null ? preset : anim;
  }
  function specCharacterAction(spec) {
    if (!spec || typeof spec !== "object") return null;
    const ss = spec.shot_spec;
    if (!ss || typeof ss !== "object" || Array.isArray(ss)) return null;
    const ch = ss.character;
    if (!ch || typeof ch !== "object") return null;
    const action = ch.action;
    if (typeof action !== "string") return null;
    const trimmed = action.trim();
    return trimmed || null;
  }
  // Staging line wins (Python render path); a canonical spec verb is
  // the fallback when no staging line exists, so shot_spec-only
  // preview scenes still get their driver. Narration is never read.
  function buildVerbContext(spec, currentAnim, dur) {
    if (!spec || typeof spec !== "object") return null;
    const d = Number(dur);
    if (!isFinite(d) || d <= 0) return null;
    let staging = null;
    if (typeof spec.action_description === "string" && spec.action_description) staging = spec.action_description;
    else if (typeof spec.visual_action === "string" && spec.visual_action) staging = spec.visual_action;
    let driver = null;
    if (staging) driver = directorVerbKeyframes(staging, currentAnim);
    if (!driver) {
      const specAction = specCharacterAction(spec);
      if (specAction) driver = driverForCanonicalVerb(specAction, currentAnim);
    }
    return driver ? { driver: driver, dur: d } : null;
  }

  function rotPt(x, y, cx, cy, ang) {
    const ca = Math.cos(ang), sa = Math.sin(ang);
    const rx = x - cx, ry = y - cy;
    return [cx + rx * ca - ry * sa, cy + rx * sa + ry * ca];
  }

  function drawCapsule(ctx, p1, p2, width, fill, outline, outlineExtra = 6) {
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    if (outline) {
      ctx.strokeStyle = outline;
      ctx.lineWidth = width + outlineExtra;
      ctx.beginPath();
      ctx.moveTo(p1[0], p1[1]);
      ctx.lineTo(p2[0], p2[1]);
      ctx.stroke();
    }
    ctx.strokeStyle = fill;
    ctx.lineWidth = width;
    ctx.beginPath();
    ctx.moveTo(p1[0], p1[1]);
    ctx.lineTo(p2[0], p2[1]);
    ctx.stroke();
  }

  function drawLimbChain(ctx, pts, width, fill, outline, outlineExtra = 6, endRadius = 0) {
    if (!pts || pts.length < 2) return;
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    const endP = pts[pts.length - 1];
    if (outline && outlineExtra > 0) {
      ctx.strokeStyle = outline;
      ctx.lineWidth = width + outlineExtra;
      ctx.beginPath();
      pts.forEach((p, idx) => (idx === 0 ? ctx.moveTo(p[0], p[1]) : ctx.lineTo(p[0], p[1])));
      ctx.stroke();
      if (endRadius > 0) {
        ctx.fillStyle = outline;
        ctx.beginPath();
        ctx.arc(endP[0], endP[1], endRadius + outlineExtra * 0.5, 0, Math.PI * 2);
        ctx.fill();
      }
    }
    ctx.strokeStyle = fill;
    ctx.lineWidth = width;
    ctx.beginPath();
    pts.forEach((p, idx) => (idx === 0 ? ctx.moveTo(p[0], p[1]) : ctx.lineTo(p[0], p[1])));
    ctx.stroke();
    if (endRadius > 0) {
      ctx.fillStyle = fill;
      ctx.beginPath();
      ctx.arc(endP[0], endP[1], endRadius, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  function resolveHandPropJs(anim, explicitProp, text) {
    const ep = String(explicitProp || "auto").trim().toLowerCase();
    const valid = new Set(["smartphone", "coffee_mug", "laptop", "pizza_slice", "cash_wad", "dumbbell", "book_doc", "magnifying_glass", "umbrella", "flashlight", "pointer_stick"]);
    if (valid.has(ep)) return ep;
    const animMap = {
      scroll_phone: "smartphone",
      drink_coffee: "coffee_mug",
      typing_furious: "laptop",
      holding_eat: "pizza_slice",
      make_it_rain: "cash_wad",
      lift_heavy: "dumbbell",
      read_shock: "book_doc",
      present_explain: "pointer_stick",
    };
    if (animMap[anim]) return animMap[anim];
    const low = String(text || "").toLowerCase();
    if (/(phone|smartphone|scroll|điện thoại|màn hình điện thoại|nhắn tin)/.test(low)) return "smartphone";
    if (/(coffee|caffeine|coffee mug|cà phê|cốc cà phê)/.test(low) && !["slump_desk", "lie_flat_floor", "kneel_plead", "faint_flat"].includes(anim)) return "coffee_mug";
    if (/(money|cash|rich|dollar|tiền mặt|tiền giấy)/.test(low) && !["lie_flat_floor", "faint_flat"].includes(anim)) return "cash_wad";
    if (/(rain|raining|storm|umbrella|mưa rơi|trời mưa|cây dù|che ô|cầm ô|cái ô)/.test(low)) return "umbrella";
    if (/(flashlight|đèn pin)/.test(low)) return "flashlight";
    return "none";
  }

  function drawHandPropJs(ctx, propId, rHandP, s, outline, flipDir = 1) {
    if (!propId || propId === "none") return;
    const [px, py] = rHandP;
    const lw = Math.max(1.5, 3.5 * s);
    ctx.save();
    ctx.translate(px, py);
    if (flipDir < 0) ctx.scale(-1, 1);
    if (propId === "smartphone") {
      drawRoundedRect(ctx, -11 * s, -24 * s, 22 * s, 32 * s, 4 * s, "#1e293b", outline, lw);
      ctx.fillStyle = "#38bdf8";
      ctx.fillRect(-8 * s, -20 * s, 16 * s, 23 * s);
    } else if (propId === "coffee_mug") {
      drawRoundedRect(ctx, -12 * s, -22 * s, 24 * s, 28 * s, 4 * s, "#f8fafc", outline, lw);
      ctx.fillStyle = "#d97706";
      ctx.fillRect(-10 * s, -12 * s, 20 * s, 10 * s);
    } else if (propId === "laptop") {
      drawRoundedRect(ctx, -22 * s, -30 * s, 54 * s, 32 * s, 4 * s, "#1e293b", outline, lw);
      ctx.fillStyle = "#38bdf8";
      ctx.fillRect(-17 * s, -24 * s, 44 * s, 21 * s);
      drawRoundedRect(ctx, -28 * s, 0, 66 * s, 9 * s, 3 * s, "#64748b", outline, lw * 0.85);
    } else if (propId === "pizza_slice") {
      ctx.fillStyle = "#facc15"; ctx.strokeStyle = outline; ctx.lineWidth = lw;
      ctx.beginPath(); ctx.moveTo(-22 * s, 4 * s); ctx.lineTo(22 * s, -8 * s); ctx.lineTo(-6 * s, -28 * s); ctx.closePath();
      ctx.fill(); ctx.stroke();
      ctx.fillStyle = "#ef4444";
      ctx.beginPath(); ctx.arc(-3 * s, -9 * s, 5 * s, 0, Math.PI * 2); ctx.fill();
    } else if (propId === "cash_wad") {
      drawRoundedRect(ctx, -18 * s, -18 * s, 38 * s, 22 * s, 3 * s, "#22c55e", outline, lw);
      drawRoundedRect(ctx, -6 * s, -18 * s, 12 * s, 22 * s, 2 * s, "#facc15", outline, Math.max(1, 2 * s));
    } else if (propId === "dumbbell") {
      ctx.strokeStyle = "#94a3b8"; ctx.lineWidth = Math.max(2, 7 * s);
      ctx.beginPath(); ctx.moveTo(-28 * s, -6 * s); ctx.lineTo(28 * s, -6 * s); ctx.stroke();
      drawRoundedRect(ctx, -36 * s, -20 * s, 14 * s, 28 * s, 3 * s, "#1e293b", outline, lw);
      drawRoundedRect(ctx, 22 * s, -20 * s, 14 * s, 28 * s, 3 * s, "#1e293b", outline, lw);
    } else if (propId === "book_doc") {
      drawRoundedRect(ctx, -18 * s, -26 * s, 36 * s, 32 * s, 3 * s, "#f8fafc", outline, lw);
      ctx.strokeStyle = outline; ctx.lineWidth = Math.max(1, 2.5 * s);
      ctx.beginPath();
      ctx.moveTo(-10 * s, -16 * s); ctx.lineTo(10 * s, -16 * s);
      ctx.moveTo(-10 * s, -8 * s); ctx.lineTo(10 * s, -8 * s);
      ctx.stroke();
    } else if (propId === "magnifying_glass") {
      ctx.strokeStyle = "#78350f"; ctx.lineWidth = Math.max(2, 6 * s);
      ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(16 * s, -18 * s); ctx.stroke();
      ctx.fillStyle = "rgba(186,230,253,0.65)"; ctx.strokeStyle = outline; ctx.lineWidth = lw;
      ctx.beginPath(); ctx.arc(22 * s, -26 * s, 16 * s, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    } else if (propId === "umbrella") {
      ctx.strokeStyle = outline; ctx.lineWidth = Math.max(2, 5 * s);
      ctx.beginPath(); ctx.moveTo(0, 12 * s); ctx.lineTo(0, -64 * s); ctx.stroke();
      ctx.fillStyle = "#ef4444"; ctx.strokeStyle = outline; ctx.lineWidth = lw;
      ctx.beginPath(); ctx.arc(0, -60 * s, 54 * s, Math.PI, 0); ctx.closePath(); ctx.fill(); ctx.stroke();
    } else if (propId === "flashlight") {
      ctx.fillStyle = "rgba(254,240,138,0.32)";
      ctx.beginPath(); ctx.moveTo(14 * s, -14 * s); ctx.lineTo(140 * s, -58 * s); ctx.lineTo(140 * s, 32 * s); ctx.closePath(); ctx.fill();
      drawRoundedRect(ctx, -12 * s, -14 * s, 30 * s, 16 * s, 3 * s, "#475569", outline, lw);
    } else if (propId === "pointer_stick") {
      ctx.strokeStyle = "#92400e"; ctx.lineWidth = Math.max(2, 5 * s);
      ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(76 * s, -56 * s); ctx.stroke();
      ctx.fillStyle = "#ef4444"; ctx.beginPath(); ctx.arc(77 * s, -55 * s, 5 * s, 0, Math.PI * 2); ctx.fill();
    }
    ctx.restore();
  }

  function drawRoundedRect(ctx, x, y, w, h, r, fill, outline, lw) {
    const rr = Math.min(r, w / 2, h / 2);
    ctx.beginPath();
    ctx.moveTo(x + rr, y);
    ctx.arcTo(x + w, y, x + w, y + h, rr);
    ctx.arcTo(x + w, y + h, x, y + h, rr);
    ctx.arcTo(x, y + h, x, y, rr);
    ctx.arcTo(x, y, x + w, y, rr);
    ctx.closePath();
    if (fill) {
      ctx.fillStyle = fill;
      ctx.fill();
    }
    if (outline) {
      ctx.strokeStyle = outline;
      ctx.lineWidth = lw;
      ctx.stroke();
    }
  }

  function drawAuraFx(ctx, auraFx, cx, cy, s, t) {
    if (!auraFx || auraFx === "none") return;
    ctx.save();
    if (auraFx === "fire") {
      for (let k = 0; k < 6; k++) {
        const ang = (k / 6) * Math.PI * 2 + t * 2.4;
        const fx = cx + Math.cos(ang) * (72 + Math.sin(t * 5 + k) * 14) * s;
        const fy = cy - ((t * 90 + k * 34) % 160) * s;
        ctx.fillStyle = k % 2 === 0 ? "rgba(249,115,22,0.55)" : "rgba(250,204,21,0.55)";
        ctx.beginPath();
        ctx.ellipse(fx, fy, 11 * s, 18 * s, 0, 0, Math.PI * 2);
        ctx.fill();
      }
    } else if (auraFx === "lightning") {
      ctx.strokeStyle = "#38bdf8";
      ctx.lineWidth = Math.max(1.5, 3.5 * s);
      for (let k = 0; k < 4; k++) {
        const a = k * 1.57 + t * 5.2;
        const r1 = 76 * s, r2 = 112 * s;
        ctx.beginPath();
        ctx.moveTo(cx + Math.cos(a) * r1, cy - 70 * s + Math.sin(a) * r1);
        ctx.lineTo(cx + Math.cos(a + 0.25) * (r1 + r2) * 0.5, cy - 70 * s + Math.sin(a + 0.25) * (r1 + r2) * 0.5);
        ctx.lineTo(cx + Math.cos(a + 0.05) * r2, cy - 70 * s + Math.sin(a + 0.05) * r2);
        ctx.stroke();
      }
    } else if (auraFx === "shadow") {
      for (let k = 0; k < 5; k++) {
        const a = t * 1.8 + k * 1.25;
        const px = cx + Math.cos(a) * 86 * s;
        const py = cy - 65 * s + Math.sin(a * 1.4) * 75 * s;
        ctx.fillStyle = "rgba(139,92,246,0.34)";
        ctx.beginPath();
        ctx.arc(px, py, (14 + Math.sin(t * 4 + k) * 4) * s, 0, Math.PI * 2);
        ctx.fill();
      }
    } else if (auraFx === "holy") {
      const pr = 95 * s * (1 + 0.06 * Math.sin(t * 3.5));
      ctx.strokeStyle = "rgba(250,204,21,0.55)";
      ctx.lineWidth = Math.max(2, 4 * s);
      ctx.beginPath();
      ctx.arc(cx, cy - 82 * s, pr, 0, Math.PI * 2);
      ctx.stroke();
    }
    ctx.restore();
  }

  function drawCreatureWingsAndTail(ctx, species, bodyCol, accentCol, tr, s, t, anim, facing, isBackLayer) {
    const hasWings = ["dragon", "phoenix", "eagle", "demon", "angel"].includes(species);
    const hasTail = ["wolf", "werewolf", "cat", "lion", "shadow_beast", "monster", "dragon", "demon", "kitsune"].includes(species);
    const sideDir = facing === "side_right" ? 1 : (facing === "side_left" ? -1 : 0);
    const isBack = facing === "back_ots";
    if (!hasWings && !hasTail) return;

    const flapSpd = ["fly_sky", "shock_jump", "panic_wave", "celebrate_jump"].includes(anim) ? 11.0 : 3.8;
    const flap = Math.sin(t * flapSpd) * (flapSpd > 6 ? 26 : 9);
    const wag = Math.sin(t * 5.2) * 16;

    // Wings: behind torso in front/side, OVER back seam in back_ots
    if (hasWings && ((isBack && !isBackLayer) || (!isBack && isBackLayer))) {
      const wingFill = species === "angel" ? "#f8fafc" : (species === "phoenix" ? accentCol : (species === "dragon" || species === "demon" ? shadeHex(bodyCol, 0.85) : bodyCol));
      const drawSingleWing = (side, angOff, scW) => {
        const [wx, wy] = tr(side * 24, -102);
        ctx.save();
        ctx.translate(wx, wy);
        ctx.scale(side * scW, scW);
        ctx.rotate(((angOff + flap * side * 0.4) * Math.PI) / 180);
        ctx.fillStyle = wingFill;
        ctx.strokeStyle = INK;
        ctx.lineWidth = Math.max(1.8, 4.5 * s);
        ctx.beginPath();
        if (species === "dragon" || species === "demon") {
          ctx.moveTo(0, 0);
          ctx.quadraticCurveTo(68 * s, -74 * s, 126 * s, -36 * s);
          ctx.quadraticCurveTo(96 * s, 6 * s, 84 * s, 38 * s);
          ctx.quadraticCurveTo(48 * s, 18 * s, 0, 26 * s);
        } else {
          ctx.moveTo(0, 0);
          ctx.quadraticCurveTo(66 * s, -66 * s, 120 * s, -16 * s);
          ctx.quadraticCurveTo(92 * s, 32 * s, 20 * s, 38 * s);
        }
        ctx.closePath();
        ctx.fill();
        ctx.stroke();
        ctx.restore();
      };
      if (sideDir !== 0) {
        drawSingleWing(-sideDir, -8, 1.0);
      } else {
        drawSingleWing(-1, -6, 0.96);
        drawSingleWing(1, 6, 0.96);
      }
    }

    // Tail: behind body in front/side, OVER back hip in back_ots
    if (hasTail && ((isBack && !isBackLayer) || (!isBack && isBackLayer))) {
      const tailSide = sideDir !== 0 ? -sideDir : -1;
      const [tx, ty] = tr(isBack ? 0 : tailSide * 30, -2);
      const count = species === "kitsune" ? 3 : 1;
      for (let i = 0; i < count; i++) {
        const spread = count > 1 ? (i - 1) * 26 : 0;
        ctx.save();
        ctx.translate(tx, ty);
        ctx.rotate((((isBack ? -90 : tailSide * 18) + wag + spread) * Math.PI) / 180);
        ctx.fillStyle = species === "kitsune" && i === 1 ? accentCol : bodyCol;
        ctx.strokeStyle = INK;
        ctx.lineWidth = Math.max(1.8, 4.5 * s);
        ctx.beginPath();
        if (species === "demon" || species === "dragon") {
          ctx.moveTo(0, -6 * s);
          ctx.quadraticCurveTo(tailSide * 58 * s, -32 * s, tailSide * 92 * s, -52 * s);
          ctx.lineTo(tailSide * 106 * s, -42 * s);
          ctx.lineTo(tailSide * 86 * s, -22 * s);
          ctx.quadraticCurveTo(tailSide * 48 * s, -12 * s, 0, 8 * s);
        } else {
          ctx.moveTo(0, -7 * s);
          ctx.quadraticCurveTo(tailSide * 54 * s, -44 * s, tailSide * 84 * s, -24 * s);
          ctx.quadraticCurveTo(tailSide * 62 * s, 10 * s, 0, 10 * s);
        }
        ctx.closePath();
        ctx.fill();
        ctx.stroke();
        ctx.restore();
      }
    }
  }

  function drawStickman(ctx, W, H, anim, t, normX = 0.5, normY = 0.67, charCfg = {}, requestRedraw = null, verbCtx = null) {
    if (!anim || anim === "none") return;

    const scale = Number(charCfg.scale || 1.05);
    const bodyState = String(charCfg.body_state || "normal").toLowerCase();
    const archetype = String(charCfg.archetype || "stickman").toLowerCase();
    const species = String(charCfg.species || "human").toLowerCase();
    const outfit = String(charCfg.outfit || "hoodie").toLowerCase();
    const auraFx = String(charCfg.aura_fx || "none").toLowerCase();
    const rigAtt = (charCfg.rig_attachments && typeof charCfg.rig_attachments === "object") ? charCfg.rig_attachments : {};
    const facing = String(charCfg.facing || "front").toLowerCase();
    const isSil = facing === "silhouette";
    const isBack = facing === "back_ots";
    const sideDir = facing === "side_right" ? 1 : (facing === "side_left" ? -1 : 0);

    let hoodieBase = charCfg.body_color || charCfg.hoodie_color || "#e8263e";
    if (bodyState === "frozen_solid") hoodieBase = "#7dd3fc";
    if (isSil) hoodieBase = "#0b0e1a";
    const accentCol = isSil ? "#7dd3fc" : (charCfg.accent_color || "#facc15");
    const hoodieDark = shadeHex(hoodieBase, 0.72);
    const hoodieHi = tintHex(hoodieBase, 0.28);
    const eyeStyle = charCfg.eye_style || "oval";
    const accessory = charCfg.accessory || "none";

    const s = (W / 1080.0) * scale;
    const pose = verbCtx ? computeVerbPose(anim, t, verbCtx) : computePose(anim, t);
    const sxM = bodyState === "bloated_2x" ? pose.sxMod * 1.15 : (bodyState === "withered_thin" ? pose.sxMod * 0.78 : pose.sxMod);
    const poseFlip = sideDir < 0 && !isBack ? -1 : 1;
    const isFullRotAnim = ["freefall", "fall_tumble", "backflip_spin", "lie_flat_floor", "faint_flat", "crawl_ground", "fly_sky"].includes(anim) || (anim === "trip_fall" && t >= 0.75);

    const baseX = W * normX;
    const baseY = H * normY;
    const hipX = baseX + pose.dx * poseFlip * s;
    const hipY = baseY + pose.dy * s;
    const rot = pose.rot * (["backflip_spin", "fall_tumble"].includes(anim) ? 1 : poseFlip);
    const legRot = isFullRotAnim ? rot : rot * 0.16;
    const effHeadTilt = pose.headTilt * poseFlip;

    // 1. Ground shadow + Backlit elongated cast shadow (skip when mid-air)
    const sMoodChar = String(charCfg.lighting_mood || "auto").toLowerCase();
    if (anim !== "freefall" && anim !== "fall_tumble" && anim !== "fly_sky" && anim !== "float_panic") {
      const groundY = baseY + 174 * s;
      const heightAbove = Math.max(0, -pose.dy);
      const shScale = Math.max(0.2, 1.0 - heightAbove / 250.0);
      const isHoriz = anim === "lie_flat_floor" || anim === "crawl_ground" || (anim === "faint_flat" && t >= 0.45);
      const shRx = (isHoriz ? 165 : 94) * s * shScale;
      const shRy = (isHoriz ? 24 : 19) * s * shScale;
      ctx.fillStyle = `rgba(10,12,22,${(0.19 * shScale).toFixed(3)})`;
      ctx.beginPath();
      ctx.ellipse(hipX, groundY, shRx * 1.18, shRy * 1.18, 0, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = `rgba(10,12,22,${(0.45 * shScale).toFixed(3)})`;
      ctx.beginPath();
      ctx.ellipse(hipX, groundY, shRx, shRy, 0, 0, Math.PI * 2);
      ctx.fill();
    }

    drawAuraFx(ctx, auraFx, hipX, hipY, s, t);

    // 1a. Complete Assembled 2D Vector Creature Renderer (Multi-Layer Skeletal Puppet + Blink + 5 Facings!)
    const isAssembledCreature = (archetype !== "stickman" && species !== "human") || archetype === "asset_sprite";
    if (isAssembledCreature) {
      const aid = String(charCfg.asset_id || "");
      const qBase = `species=${encodeURIComponent(species)}&asset_id=${encodeURIComponent(aid)}&facing=${encodeURIComponent(facing)}&c1=${encodeURIComponent(hoodieBase)}&c2=${encodeURIComponent(accentCol)}&svg_key=${encodeURIComponent(charCfg.svg_key || "")}`;
      const manifestUrl = `/api/characters/rig_manifest?${qBase}`;
      const manifest = getCachedRigManifest(manifestUrl, requestRedraw);
      const spSize = 365 * s;
      const scaleSp = spSize / 512.0;
      const cxTgt = hipX;
      const cyTgt = hipY - 68 * s;
      const baseLeanDeg = (rot + sideDir * 0.08) * (180 / Math.PI);

      if (manifest && manifest.has_layers && Array.isArray(manifest.layer_order)) {
        const layerImgs = {};
        let allReady = true;
        for (const lname of manifest.layer_order) {
          const lurl = `/api/characters/layer.png?${qBase}&layer=${encodeURIComponent(lname)}&size=384`;
          const lim = getCachedImage(lurl, requestRedraw);
          if (!lim) allReady = false;
          else layerImgs[lname] = lim;
        }
        if (allReady) {
          const hasWings = !!manifest.has_wings;
          const flapSpd = ["fly_sky", "shock_jump", "jump_leap", "backflip_spin", "celebrate_jump", "panic_wave", "fall_tumble"].includes(anim) ? 13.0 : (["laugh_happy", "laugh_belly", "punch_strike", "punch_combo", "kick_heavy", "kick_attack", "pose_victory_v"].includes(anim) ? 7.0 : 3.2);
          const flapAmp = ["fly_sky", "shock_jump", "jump_leap", "backflip_spin", "celebrate_jump", "panic_wave", "fall_tumble"].includes(anim) ? 24.0 : (["laugh_happy", "laugh_belly", "punch_strike", "punch_combo", "kick_attack"].includes(anim) ? 14.0 : 5.0);
          const wingDeg = hasWings ? Math.sin(t * flapSpd) * flapAmp : 0.0;

          const walkSpd = ["run_fast", "walk_loop", "walk_casual", "walk_sneak", "sneak_tiptoe", "crawl_ground", "climb_ladder"].includes(anim) ? 10.5 : 3.2;
          const stepAmp = ["run_fast", "walk_loop", "walk_casual", "walk_sneak", "sneak_tiptoe", "crawl_ground", "climb_ladder"].includes(anim) ? 10.0 : 2.5;
          const tailDeg = Math.sin(t * (["punch_strike", "punch_combo", "kick_heavy", "kick_attack", "run_fast"].includes(anim) ? 12.0 : 4.2)) * (["punch_strike", "punch_combo", "run_fast", "laugh_happy", "laugh_belly", "kick_attack"].includes(anim) ? 18.0 : 8.0);
          const headDeg = anim === "nod_agree" ? Math.sin(t * 7.5) * 14.0 : (anim === "scared_shake" ? Math.sin(t * 22.0) * 6.0 : Math.sin(t * 2.4) * 4.0);
          const headDy = (anim === "nod_agree" ? -Math.abs(Math.sin(t * 7.5)) * 8.0 : Math.sin(t * 3.2) * 3.5) * s;
          const legDeg = ["fly_sky", "freefall"].includes(anim) ? 12.0 : Math.sin(t * walkSpd) * stepAmp;
          const legDy = (["walk_loop", "walk_casual", "walk_sneak", "run_fast", "celebrate_jump", "jump_leap"].includes(anim) ? -Math.abs(Math.sin(t * walkSpd)) * 8.0 * s : 0.0);
          const breatheDy = Math.sin(t * 3.2) * 3.0 * s;
          const pivots = manifest.pivots || {};

          for (const lname of manifest.layer_order) {
            const lim = layerImgs[lname];
            const piv = pivots[lname] || [256.0, 256.0];
            let ldeg = baseLeanDeg;
            let ldy = breatheDy;
            if (lname === "wing_l") ldeg -= wingDeg;
            else if (lname === "wing_r") ldeg += wingDeg;
            else if (lname === "tail") ldeg += tailDeg;
            else if (lname === "head") { ldeg += headDeg; ldy += headDy; }
            else if (lname === "legs") { ldeg += legDeg; ldy += legDy; }

            ctx.save();
            ctx.translate(cxTgt, cyTgt);
            ctx.scale(sxM, pose.syMod);
            ctx.translate((piv[0] - 256.0) * scaleSp, (piv[1] - 256.0) * scaleSp + ldy);
            ctx.rotate((ldeg * Math.PI) / 180);
            ctx.drawImage(lim, -piv[0] * scaleSp, -piv[1] * scaleSp, spSize, spSize);
            ctx.restore();
          }

          // Natural 3.4s automatic eye blink!
          const blinkCycle = t % 3.4;
          if (blinkCycle > 3.24 && !manifest.is_back && Array.isArray(manifest.eyes) && manifest.eyes.length) {
            const hpiv = pivots.head || [256.0, 180.0];
            const hc = String(manifest.head_col || "#ffffff");
            ctx.save();
            ctx.translate(cxTgt, cyTgt);
            ctx.scale(sxM, pose.syMod);
            ctx.translate((hpiv[0] - 256.0) * scaleSp, (hpiv[1] - 256.0) * scaleSp + breatheDy + headDy);
            ctx.rotate(((baseLeanDeg + headDeg) * Math.PI) / 180);
            for (const eye of manifest.eyes) {
              const rx = (eye[0] - hpiv[0]) * scaleSp;
              const ry = (eye[1] - hpiv[1]) * scaleSp;
              const rr = Math.max(2.5, eye[2] * scaleSp * 1.08);
              ctx.fillStyle = hc;
              ctx.beginPath();
              ctx.arc(rx, ry, rr, 0, Math.PI * 2);
              ctx.fill();
              ctx.strokeStyle = INK;
              ctx.lineWidth = Math.max(1.8, 3.8 * s);
              ctx.beginPath();
              ctx.moveTo(rx - rr, ry + 1);
              ctx.lineTo(rx + rr, ry + 1);
              ctx.stroke();
            }
            ctx.restore();
          }
          return;
        }
      }

      const url = `/api/characters/sprite.png?${qBase}`;
      const im = getCachedImage(url, requestRedraw);
      if (im) {
        ctx.save();
        ctx.translate(cxTgt, cyTgt);
        ctx.rotate(rot + sideDir * 0.08);
        ctx.scale(sxM, pose.syMod);
        ctx.drawImage(im, -spSize / 2, -spSize / 2, spSize, spSize);
        ctx.restore();
      }
      return;
    }

    const tr = (lx, ly) => rotPt(hipX + lx * sxM * s, hipY + ly * pose.syMod * s, hipX, hipY, rot);
    const trHip = (lx, ly) => rotPt(hipX + lx * sxM * s, hipY + ly * pose.syMod * s, hipX, hipY, legRot);
    const drawSocket = (aid, px, py, sz, angDeg = 0, flipX = false) => {
      if (!aid || aid === "none") return;
      const url = `/api/vector-assets/${encodeURIComponent(aid)}.png${flipX ? "?flip=1" : ""}`;
      const im = getCachedImage(url, requestRedraw);
      if (!im) return;
      ctx.save();
      ctx.translate(px, py);
      if (Math.abs(angDeg) > 0.3) ctx.rotate((angDeg * Math.PI) / 180);
      ctx.drawImage(im, -sz / 2, -sz / 2, sz, sz);
      ctx.restore();
    };

    const torsoLen = 124;
    if (archetype !== "stickman") {
      drawCreatureWingsAndTail(ctx, species, hoodieBase, accentCol, tr, s, t, anim, facing, true);
    }
    if (rigAtt.back_wings) {
      const wId = String(rigAtt.back_wings);
      const flapSpd = ["fly_sky", "shock_jump", "panic_wave", "celebrate_jump"].includes(anim) ? 12.0 : 4.5;
      if (wId.endsWith("-wings") || wId.endsWith("_wings")) {
        const [wcx, wcy] = tr(0, -torsoLen + 26);
        const flapSc = 1.0 + Math.sin(t * flapSpd) * (flapSpd > 6 ? 0.14 : 0.05);
        drawSocket(wId, wcx, wcy, 360 * s * flapSc, (rot * 180) / Math.PI, false);
      } else {
        const flapDeg = Math.sin(t * flapSpd) * (flapSpd > 6 ? 26 : 10);
        const [wlx, wly] = tr(-118, -torsoLen + 12);
        const [wrx, wry] = tr(118, -torsoLen + 12);
        drawSocket(wId, wlx, wly, 275 * s, -12 + flapDeg, true);
        drawSocket(wId, wrx, wry, 275 * s, 12 - flapDeg, false);
      }
    }
    if (rigAtt.back_pack) {
      const [bpx, bpy] = tr(-20, -torsoLen * 0.56);
      drawSocket(rigAtt.back_pack, bpx, bpy, 115 * s, (rot * 180) / Math.PI, false);
    }
    if (rigAtt.hip_tail) {
      const [htx, hty] = tr(-48, 8);
      drawSocket(rigAtt.hip_tail, htx, hty, 105 * s, Math.sin(t * 4.2) * 18, false);
    }
    const limbJoints = (orig, a1, len1, a2, len2, ptFn = tr) => {
      const [ox, oy] = orig;
      const mx = ox + Math.cos(a1) * len1 * poseFlip;
      const my = oy + Math.sin(a1) * len1;
      const ex = mx + Math.cos(a2) * len2 * poseFlip;
      const ey = my + Math.sin(a2) * len2;
      return [ptFn(ox, oy), ptFn(mx, my), ptFn(ex, ey)];
    };

    const uArm = 64, lArm = 60;
    const uLeg = 82, lLeg = 80;
    const olExtra = Math.max(2, 8 * s);
    const fatLimbK = bodyState === "bloated_2x" ? 1.44 : (bodyState === "withered_thin" ? 0.70 : 1.0);
    const limbW = Math.max(2.5, 25 * s * fatLimbK);
    const sleeveW = Math.max(3, 32 * s * fatLimbK);
    const hr = 14.5 * s * (bodyState === "bloated_2x" ? 1.24 : 1.0);

    const isCreature = archetype !== "stickman" && species !== "human";
    const limbColFront = isSil ? "#12182a" : (isCreature ? hoodieBase : WHITE);
    const limbColBack = isSil ? "#0b0e1a" : (isCreature ? hoodieDark : (sideDir !== 0 ? "#c8d2e6" : WHITE_SHADE));

    const headC = tr(sideDir * 6, -torsoLen - 62);
    const hipOff = (sideDir !== 0 ? 11 : 21) * (bodyState === "bloated_2x" ? 1.45 : 1.0);
    const shOff = (sideDir !== 0 ? 17 : 35) * (bodyState === "bloated_2x" ? 1.38 : 1.0);
    const [lHipP, lKneeP, lFootP] = limbJoints([-hipOff * poseFlip, 4], pose.lHip, uLeg, pose.lKn, lLeg, trHip);
    const [rHipP, rKneeP, rFootP] = limbJoints([hipOff * poseFlip, 4], pose.rHip, uLeg, pose.rKn, lLeg, trHip);
    const [lShP, lElbP, lHandP] = limbJoints([-shOff * poseFlip, -torsoLen + 18], pose.lSh, uArm, pose.lEl, lArm, tr);
    const [rShP, rElbP, rHandP] = limbJoints([shOff * poseFlip, -torsoLen + 18], pose.rSh, uArm, pose.rEl, lArm, tr);

    // 2. Back arm (seamless forearm+hand union behind overlapping hoodie sleeve)
    drawLimbChain(ctx, [lElbP, lHandP], limbW, limbColBack, INK, olExtra, hr);
    drawCapsule(ctx, lShP, lElbP, sleeveW, hoodieDark, INK, olExtra);

    // 3. Legs (2-pass seamless knee union + clear front/back depth contrast) & Direction-Aware Sneakers
    [[lHipP, lKneeP, lFootP, limbColBack], [rHipP, rKneeP, rFootP, limbColFront]].forEach(([hp, kp, fp, col]) => {
      drawLimbChain(ctx, [hp, kp, fp], limbW, col, INK, olExtra, 0);
      const [sx, sy] = fp;
      const sw = 28 * s, sh = 15 * s;
      if (isBack) {
        drawRoundedRect(ctx, sx - sw * 0.72, sy - sh * 0.65, sw * 1.44, sh * 1.55, Math.max(2, 9 * s), SHOE_BLACK, INK, Math.max(1.5, 4 * s));
        drawRoundedRect(ctx, sx - sw * 0.48, sy - sh * 0.45, sw * 0.96, sh * 0.55, Math.max(1, 4 * s), hoodieBase, null, 0);
      } else if (sideDir < 0) {
        drawRoundedRect(ctx, sx - sw * 1.22, sy - sh * 0.65, sw * 1.84, sh * 1.6, Math.max(2, 9 * s), SHOE_BLACK, INK, Math.max(1.5, 4 * s));
        drawRoundedRect(ctx, sx + sw * 0.15, sy - sh * 0.42, sw * 0.41, sh * 0.87, Math.max(1, 4 * s), hoodieBase, null, 0);
        ctx.strokeStyle = WHITE;
        ctx.lineWidth = Math.max(1.5, 5 * s);
        ctx.beginPath();
        ctx.moveTo(sx - sw * 1.12, sy + sh * 0.68);
        ctx.lineTo(sx + sw * 0.54, sy + sh * 0.68);
        ctx.stroke();
      } else {
        drawRoundedRect(ctx, sx - sw * 0.62, sy - sh * 0.65, sw * 1.84, sh * 1.6, Math.max(2, 9 * s), SHOE_BLACK, INK, Math.max(1.5, 4 * s));
        drawRoundedRect(ctx, sx - sw * 0.56, sy - sh * 0.42, sw * 0.41, sh * 0.87, Math.max(1, 4 * s), hoodieBase, null, 0);
        ctx.strokeStyle = WHITE;
        ctx.lineWidth = Math.max(1.5, 5 * s);
        ctx.beginPath();
        ctx.moveTo(sx - sw * 0.54, sy + sh * 0.68);
        ctx.lineTo(sx + sw * 1.12, sy + sh * 0.68);
        ctx.stroke();
      }
    });

    // 4. Sculpted Torso (5-Facing Aware + Obese/Thin Body State Proportions!)
    const isFat = bodyState === "bloated_2x";
    const isThin = bodyState === "withered_thin";
    const rawShW = bodyState === "chest_buff" ? 58 : (isFat ? 58 : (isThin ? 29 : (isCreature ? 46 : 40)));
    const shW = sideDir !== 0 ? Math.round(rawShW * 0.80) : rawShW;
    let torsoPts, shadePts, hiPts;
    if (isFat) {
      const fBulge = sideDir !== 0 ? sideDir * 72 : 0;
      const bBack = sideDir !== 0 ? -sideDir * 44 : 0;
      if (sideDir !== 0) {
        const frontX = (lx) => (sideDir > 0 ? lx : -lx);
        torsoPts = [
          tr(-shW, -torsoLen + 6), tr(shW, -torsoLen + 6),
          tr(frontX(62), -torsoLen * 0.62), tr(frontX(80), -torsoLen * 0.22),
          tr(frontX(68), 10), tr(frontX(46), 22),
          tr(-frontX(42), 22), tr(-frontX(48), -8), tr(bBack, -torsoLen * 0.55),
        ];
        shadePts = [tr(-shW, -torsoLen + 6), tr(-Math.round(shW * 0.25), -torsoLen + 6), tr(-frontX(18), 22), tr(-frontX(42), 22), tr(-frontX(48), -8), tr(bBack, -torsoLen * 0.55)];
        hiPts = [tr(frontX(30), -torsoLen * 0.65), tr(frontX(62), -torsoLen * 0.55), tr(frontX(74), -torsoLen * 0.20), tr(frontX(48), -torsoLen * 0.15)];
      } else {
        torsoPts = [
          tr(-shW, -torsoLen + 6), tr(shW, -torsoLen + 6),
          tr(82, -torsoLen * 0.56), tr(92, -torsoLen * 0.18), tr(78, 12), tr(56, 24),
          tr(-56, 24), tr(-78, 12), tr(-92, -torsoLen * 0.18), tr(-82, -torsoLen * 0.56),
        ];
        shadePts = [tr(-shW, -torsoLen + 6), tr(-24, -torsoLen + 6), tr(-28, 24), tr(-56, 24), tr(-78, 12), tr(-92, -torsoLen * 0.18), tr(-82, -torsoLen * 0.56)];
        hiPts = [tr(34, -torsoLen + 10), tr(72, -torsoLen * 0.52), tr(84, -torsoLen * 0.18), tr(50, -torsoLen * 0.14)];
      }
      void fBulge;
    } else {
      const waistW = isThin ? (sideDir !== 0 ? 25 : 33) : (sideDir !== 0 ? 39 : 50);
      const hemW = isThin ? (sideDir !== 0 ? 23 : 29) : (sideDir !== 0 ? 35 : 44);
      const midW = Math.round((shW + waistW) * 0.50);
      const midCurveX = Math.sin(rot) * 9;
      torsoPts = [
        tr(-shW, -torsoLen + 8),
        tr(0, -torsoLen + 4),
        tr(shW, -torsoLen + 8),
        tr(midW + midCurveX, -torsoLen * 0.45),
        tr(waistW, 6),
        tr(hemW, 17),
        tr(0, 20),
        tr(-hemW, 17),
        tr(-waistW, 6),
        tr(-midW + midCurveX, -torsoLen * 0.45),
      ];
      shadePts = [tr(-shW, -torsoLen + 8), tr(-Math.round(shW * 0.3), -torsoLen + 6), tr(-Math.round(hemW * 0.32), 20), tr(-hemW, 17), tr(-waistW, 6), tr(-midW + midCurveX, -torsoLen * 0.45)];
      hiPts = [tr(Math.round(shW * 0.52), -torsoLen + 8), tr(Math.round(shW * 0.9), -torsoLen + 8), tr(Math.round(midW * 0.88) + midCurveX, -torsoLen * 0.45), tr(Math.round(waistW * 0.9), 6), tr(Math.round(waistW * 0.6), 6)];
    }
    ctx.fillStyle = hoodieBase;
    ctx.beginPath();
    torsoPts.forEach((p, idx) => (idx === 0 ? ctx.moveTo(p[0], p[1]) : ctx.lineTo(p[0], p[1])));
    ctx.closePath();
    ctx.fill();

    // Shade & Highlight bands
    ctx.fillStyle = hoodieDark;
    ctx.beginPath();
    shadePts.forEach((p, idx) => (idx === 0 ? ctx.moveTo(p[0], p[1]) : ctx.lineTo(p[0], p[1])));
    ctx.closePath();
    ctx.fill();

    ctx.fillStyle = hoodieHi;
    ctx.beginPath();
    hiPts.forEach((p, idx) => (idx === 0 ? ctx.moveTo(p[0], p[1]) : ctx.lineTo(p[0], p[1])));
    ctx.closePath();
    ctx.fill();

    if (isCreature && !isBack && !isSil) {
      // Beast/Animal/Mythical chest & belly plate
      const bellyShift = sideDir * 10;
      const chestPts = [tr(bellyShift - 20, -torsoLen + 20), tr(bellyShift + 20, -torsoLen + 20), tr(bellyShift + 24, 6), tr(bellyShift - 24, 6)];
      ctx.fillStyle = accentCol;
      ctx.beginPath();
      chestPts.forEach((p, idx) => (idx === 0 ? ctx.moveTo(p[0], p[1]) : ctx.lineTo(p[0], p[1])));
      ctx.closePath();
      ctx.fill();
      if (species === "golem") {
        const [gx, gy] = tr(bellyShift, -torsoLen * 0.56);
        ctx.fillStyle = accentCol;
        ctx.strokeStyle = INK;
        ctx.lineWidth = Math.max(1.5, 3 * s);
        ctx.beginPath(); ctx.arc(gx, gy, 15 * s, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      }
    } else if (!isBack && !isCreature) {
      const pkShift = sideDir * 8;
      if (outfit === "suit_tie") {
        const shPts = [tr(pkShift - 14, -torsoLen + 8), tr(pkShift + 14, -torsoLen + 8), tr(pkShift + 2, -torsoLen + 56)];
        ctx.fillStyle = WHITE; ctx.strokeStyle = INK; ctx.lineWidth = Math.max(1, 2.5 * s);
        ctx.beginPath(); shPts.forEach((p, i) => (i === 0 ? ctx.moveTo(p[0], p[1]) : ctx.lineTo(p[0], p[1]))); ctx.closePath(); ctx.fill(); ctx.stroke();
        const tiePts = [tr(pkShift - 4, -torsoLen + 18), tr(pkShift + 4, -torsoLen + 18), tr(pkShift + 6, -36), tr(pkShift, -24), tr(pkShift - 6, -36)];
        ctx.fillStyle = "#dc2626"; ctx.lineWidth = Math.max(1, 2 * s);
        ctx.beginPath(); tiePts.forEach((p, i) => (i === 0 ? ctx.moveTo(p[0], p[1]) : ctx.lineTo(p[0], p[1]))); ctx.closePath(); ctx.fill(); ctx.stroke();
      } else if (outfit === "apron") {
        const apPts = [tr(pkShift - 22, -torsoLen + 26), tr(pkShift + 22, -torsoLen + 26), tr(pkShift + 28, 14), tr(pkShift - 28, 14)];
        ctx.fillStyle = WHITE; ctx.strokeStyle = INK; ctx.lineWidth = Math.max(1, 3 * s);
        ctx.beginPath(); apPts.forEach((p, i) => (i === 0 ? ctx.moveTo(p[0], p[1]) : ctx.lineTo(p[0], p[1]))); ctx.closePath(); ctx.fill(); ctx.stroke();
      } else if (outfit === "lab_coat") {
        const coatPts = [tr(pkShift - 13, -torsoLen + 8), tr(pkShift + 13, -torsoLen + 8), tr(pkShift + 10, 14), tr(pkShift - 10, 14)];
        ctx.fillStyle = "#38bdf8"; ctx.beginPath(); coatPts.forEach((p, i) => (i === 0 ? ctx.moveTo(p[0], p[1]) : ctx.lineTo(p[0], p[1]))); ctx.closePath(); ctx.fill();
        ctx.strokeStyle = INK; ctx.lineWidth = Math.max(1, 2.5 * s);
        const [st0, st1] = [tr(pkShift, -torsoLen + 8), tr(pkShift, 14)];
        ctx.beginPath(); ctx.moveTo(st0[0], st0[1]); ctx.lineTo(st1[0], st1[1]); ctx.stroke();
      } else if (outfit !== "casual_tee") {
        const pocketPts = [tr(pkShift - 20, -30), tr(pkShift + 20, -30), tr(pkShift + 26, 4), tr(pkShift - 26, 4)];
        ctx.strokeStyle = INK;
        ctx.lineWidth = Math.max(1.2, 3.5 * s);
        ctx.beginPath();
        pocketPts.forEach((p, idx) => (idx === 0 ? ctx.moveTo(p[0], p[1]) : ctx.lineTo(p[0], p[1])));
        ctx.closePath();
        ctx.stroke();
      }
    } else if (isBack) {
      // Back-view center spine seam / scales
      const [bt, bb] = [tr(0, -torsoLen + 14), tr(0, 14)];
      ctx.strokeStyle = hoodieDark;
      ctx.lineWidth = Math.max(2, 4.5 * s);
      ctx.beginPath(); ctx.moveTo(bt[0], bt[1]); ctx.lineTo(bb[0], bb[1]); ctx.stroke();
      if (["dragon", "shark", "monster"].includes(species)) {
        for (let k = 0; k < 3; k++) {
          const [sxP, syP] = tr(0, -torsoLen + 28 + k * 34);
          ctx.fillStyle = accentCol;
          ctx.strokeStyle = INK;
          ctx.lineWidth = Math.max(1.2, 3 * s);
          ctx.beginPath();
          ctx.moveTo(sxP - 8 * s, syP + 10 * s);
          ctx.lineTo(sxP, syP - 12 * s);
          ctx.lineTo(sxP + 8 * s, syP + 10 * s);
          ctx.closePath();
          ctx.fill();
          ctx.stroke();
        }
      }
    }

    ctx.strokeStyle = isSil ? "#7dd3fc" : INK;
    ctx.lineWidth = Math.max(2, 5 * s);
    ctx.beginPath();
    torsoPts.forEach((p, idx) => (idx === 0 ? ctx.moveTo(p[0], p[1]) : ctx.lineTo(p[0], p[1])));
    ctx.closePath();
    ctx.stroke();

    // Hoodie Collar + Drawstrings (only when hoodie/creature)
    if (outfit === "hoodie" || isCreature) {
      drawCapsule(ctx, tr(-shW * 0.85, -torsoLen + 4), tr(shW * 0.85, -torsoLen + 4), Math.max(3, 20 * s), hoodieBase, INK, Math.max(2, 6 * s));
    }
    if (!isBack && !isCreature && outfit === "hoodie") {
      const swAng = pose.stringSwing;
      [-10 + sideDir * 8, 10 + sideDir * 8].forEach((sxd) => {
        const pTop = tr(sxd, -torsoLen + 12);
        const pBot = tr(sxd + Math.sin(swAng) * 22, -torsoLen + 48 - Math.abs(Math.sin(swAng)) * 10);
        drawCapsule(ctx, pTop, pBot, Math.max(1.2, 3.5 * s), WHITE, INK, Math.max(1.2, 2.5 * s));
      });
    }

    // 5. Front arm (right, seamless forearm+hand behind sleeve) + hand props
    drawLimbChain(ctx, [rElbP, rHandP], limbW, limbColFront, INK, olExtra, hr);
    drawCapsule(ctx, rShP, rElbP, sleeveW, hoodieBase, INK, olExtra);

    if (pose.fx === "eat_prop") {
      ctx.save();
      ctx.translate(rHandP[0], rHandP[1] - 8 * s);
      ctx.rotate(-0.35);
      ctx.fillStyle = "#facc15";
      ctx.strokeStyle = INK;
      ctx.lineWidth = Math.max(1.2, 3 * s);
      ctx.beginPath();
      ctx.moveTo(0, -28 * s);
      ctx.lineTo(22 * s, 14 * s);
      ctx.lineTo(-22 * s, 14 * s);
      ctx.closePath();
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = "#d97706";
      ctx.fillRect(-22 * s, 10 * s, 44 * s, 8 * s);
      ctx.restore();
    } else if (!isSil && !isBack) {
      const resolvedProp = resolveHandPropJs(anim, charCfg.hand_prop, charCfg.narration || "");
      drawHandPropJs(ctx, resolvedProp, rHandP, s, INK, poseFlip);
    }

    // Back-view Creature Wings & Tail layered cleanly behind head/shoulders when back_ots
    if (archetype !== "stickman") {
      drawCreatureWingsAndTail(ctx, species, hoodieBase, accentCol, tr, s, t, anim, facing, false);
    }

    // 6. Cel-shaded Head (5 Facings: front, side_right, side_left, back_ots, silhouette)
    const headR = 59 * s;
    const [hx, hy] = headC;
    const headLw = Math.max(2, 6 * s);
    const eyeAng = rot + effHeadTilt;

    // 6a. Creature Head Silhouettes Behind Head (Lion Mane / Sharp Ears / Horns / Dorsal Fin)
    if (isCreature) {
      ctx.save();
      ctx.translate(hx, hy);
      ctx.rotate(eyeAng);
      ctx.strokeStyle = isSil ? "#7dd3fc" : INK;
      ctx.lineWidth = Math.max(2, 5 * s);
      if (species === "lion") {
        ctx.fillStyle = isSil ? "#0c101c" : accentCol;
        ctx.beginPath();
        for (let k = 0; k < 16; k++) {
          const a = (k / 16) * Math.PI * 2;
          const r = k % 2 === 0 ? headR * 1.42 : headR * 1.12;
          const px = Math.cos(a) * r - sideDir * 8 * s;
          const py = Math.sin(a) * r;
          if (k === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
        }
        ctx.closePath(); ctx.fill(); ctx.stroke();
      } else if (["wolf", "werewolf", "cat", "kitsune"].includes(species)) {
        [-1, 1].forEach((side) => {
          const ex = side * 38 * s - sideDir * 10 * s;
          ctx.fillStyle = isSil ? "#0c101c" : hoodieBase;
          ctx.beginPath();
          ctx.moveTo(ex - 20 * s, -28 * s);
          ctx.lineTo(ex + side * 8 * s, -92 * s);
          ctx.lineTo(ex + 20 * s, -40 * s);
          ctx.closePath(); ctx.fill(); ctx.stroke();
          if (!isBack && !isSil) {
            ctx.fillStyle = accentCol;
            ctx.beginPath();
            ctx.moveTo(ex - 10 * s, -36 * s);
            ctx.lineTo(ex + side * 6 * s, -76 * s);
            ctx.lineTo(ex + 10 * s, -42 * s);
            ctx.closePath(); ctx.fill();
          }
        });
      } else if (species === "bear") {
        [-1, 1].forEach((side) => {
          ctx.fillStyle = isSil ? "#0c101c" : hoodieBase;
          ctx.beginPath(); ctx.arc(side * 44 * s - sideDir * 8 * s, -44 * s, 21 * s, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        });
      } else if (["dragon", "demon", "monster"].includes(species)) {
        [-1, 1].forEach((side) => {
          ctx.fillStyle = isSil ? "#0c101c" : accentCol;
          ctx.beginPath();
          ctx.moveTo(side * 22 * s, -44 * s);
          ctx.quadraticCurveTo(side * 58 * s, -74 * s, side * 44 * s, -104 * s);
          ctx.quadraticCurveTo(side * 34 * s, -74 * s, side * 8 * s, -50 * s);
          ctx.closePath(); ctx.fill(); ctx.stroke();
        });
      } else if (species === "shark") {
        ctx.fillStyle = isSil ? "#0c101c" : hoodieBase;
        ctx.beginPath();
        ctx.moveTo(-16 * s, -52 * s);
        ctx.quadraticCurveTo(4 * s, -104 * s, 26 * s, -96 * s);
        ctx.lineTo(18 * s, -48 * s);
        ctx.closePath(); ctx.fill(); ctx.stroke();
      } else if (["eagle", "phoenix"].includes(species)) {
        ctx.fillStyle = isSil ? "#0c101c" : accentCol;
        ctx.beginPath();
        ctx.moveTo(-20 * s, -48 * s);
        ctx.lineTo(-4 * s, -96 * s);
        ctx.lineTo(12 * s, -54 * s);
        ctx.lineTo(28 * s, -86 * s);
        ctx.lineTo(30 * s, -44 * s);
        ctx.closePath(); ctx.fill(); ctx.stroke();
      } else if (species === "angel") {
        ctx.strokeStyle = "#facc15";
        ctx.lineWidth = Math.max(2.5, 6 * s);
        ctx.beginPath();
        ctx.ellipse(0, -76 * s, 38 * s, 11 * s, 0, 0, Math.PI * 2);
        ctx.stroke();
      }
      ctx.restore();
    }

    const headFill = isSil ? "#0c101c" : (isCreature ? hoodieDark : WHITE_SHADE);
    const headLit = isSil ? "#12182a" : (isCreature ? hoodieBase : WHITE);
    ctx.fillStyle = headFill;
    ctx.beginPath();
    if (species === "golem") {
      drawRoundedRect(ctx, hx - headR * 0.92, hy - headR * 0.92, headR * 1.84, headR * 1.84, 18 * s, headFill, isSil ? "#7dd3fc" : INK, headLw);
    } else {
      ctx.arc(hx, hy, headR, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = headLit;
      ctx.beginPath();
      ctx.arc(hx + 5 * s, hy - 5 * s, headR * 0.89, 0, Math.PI * 2);
      ctx.fill();
    }

    if (!isSil && species !== "golem") {
      ctx.fillStyle = "rgba(255,255,255,0.68)";
      ctx.beginPath();
      ctx.ellipse(hx + 26 * s, hy - 34 * s, 10 * s, 7 * s, -0.4, 0, Math.PI * 2);
      ctx.fill();
    }

    if (species !== "golem") {
      ctx.strokeStyle = isSil ? "#7dd3fc" : INK;
      ctx.lineWidth = headLw;
      ctx.beginPath();
      ctx.arc(hx, hy, headR, 0, Math.PI * 2);
      ctx.stroke();
    }

    let em = pose.eyeMode;
    if (em === "normal" && eyeStyle === "wide_cartoon") em = "wide";
    const bm = pose.browMode;
    const eyeStateChar = String(charCfg.eye_state || "").toLowerCase();
    const hasEyeBags = eyeStateChar === "eye_bags" || eyeStateChar === "bloodshot";
    const hasBloodshot = eyeStateChar === "bloodshot";
    if (eyeStateChar === "closed_tight" && em !== "blink") em = "closed_tight";
    else if (hasBloodshot && (em === "normal" || em === "tired")) em = "wide";
    const hasPhoneGlow = !!charCfg.phone_glow;

    if (facing === "back_ots") {
      // Back-View: Sculpted Hoodie Hood / Creature Back-of-Head, NO eyes/mouth!
      ctx.fillStyle = species === "reaper" || !isCreature ? hoodieBase : hoodieDark;
      ctx.strokeStyle = INK;
      ctx.lineWidth = Math.max(1.8, 5 * s);
      ctx.beginPath();
      if (!isCreature || species === "reaper") {
        // Stream C (fix-6): one uniform hood over the whole head —
        // the old partial arc left a white crescent + diagonal seam
        // (split white/red head). Mirror of Python.
        ctx.arc(hx, hy, headR * 0.94, 0, Math.PI * 2);
        ctx.closePath();
        ctx.fill();
        ctx.stroke();
      } else {
        ctx.arc(hx, hy, headR * 0.94, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();
      }
      ctx.strokeStyle = shadeHex(hoodieBase, 0.58);
      ctx.lineWidth = Math.max(1.5, 5 * s);
      ctx.beginPath();
      ctx.moveTo(hx, hy - headR * 0.35);
      ctx.lineTo(hx, hy + headR * 0.95);
      ctx.stroke();
    } else if (isSil) {
      // Backlit Silhouette: Pure dark figure with luminous glowing white eyes
      const fShift = sideDir * 18 * s;
      [-1, 1].forEach((side) => {
        const isFar = (sideDir > 0 && side < 0) || (sideDir < 0 && side > 0);
        const scE = isFar ? 0.65 : 1.0;
        const [ex, ey] = rotPt(hx + fShift + side * 19 * s * scE, hy - 2 * s, hx, hy, eyeAng);
        ctx.fillStyle = "rgba(186,230,253,0.42)";
        ctx.beginPath(); ctx.ellipse(ex, ey, 16 * s * scE, 12 * s, eyeAng, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = "#ffffff";
        ctx.beginPath(); ctx.ellipse(ex, ey, 10 * s * scE, 7 * s, eyeAng, 0, Math.PI * 2); ctx.fill();
      });
    } else {
      const faceShift = sideDir * 14 * s;
      // Side Profile Snout / Beak / Smooth Cartoon Nose for clean 3/4 Side View!
      if (sideDir !== 0) {
        const noseBaseX = ["eagle", "phoenix"].includes(species) || isCreature ? (headR + 6 * s) : (headR - 12 * s);
        const [nx, ny] = rotPt(hx + sideDir * noseBaseX, hy + 6 * s, hx, hy, eyeAng);
        ctx.save();
        ctx.translate(nx, ny);
        ctx.rotate(eyeAng);
        ctx.fillStyle = ["eagle", "phoenix"].includes(species) ? "#facc15" : (isCreature ? accentCol : WHITE);
        ctx.strokeStyle = INK;
        ctx.lineWidth = Math.max(1.5, 4 * s);
        ctx.beginPath();
        if (["eagle", "phoenix"].includes(species)) {
          ctx.moveTo(-sideDir * 14 * s, -10 * s);
          ctx.lineTo(sideDir * 24 * s, 2 * s);
          ctx.lineTo(-sideDir * 12 * s, 14 * s);
          ctx.closePath();
        } else if (isCreature) {
          ctx.moveTo(-sideDir * 14 * s, -10 * s);
          ctx.quadraticCurveTo(sideDir * 22 * s, -4 * s, sideDir * 18 * s, 14 * s);
          ctx.lineTo(-sideDir * 14 * s, 18 * s);
          ctx.closePath();
        } else {
          // Stream C (fix-6): human nose is a short stroke, not a
          // closed triangle (mirror of Python). An open 2-point path
          // fills nothing and strokes as the tick.
          ctx.moveTo(0, -8 * s);
          ctx.lineTo(0, 3 * s);
        }
        ctx.fill();
        ctx.stroke();
        ctx.restore();
      } else if (["eagle", "phoenix"].includes(species)) {
        // Front beak
        const [bx, by] = rotPt(hx, hy + 14 * s, hx, hy, eyeAng);
        ctx.save(); ctx.translate(bx, by); ctx.rotate(eyeAng);
        ctx.fillStyle = "#facc15"; ctx.strokeStyle = INK; ctx.lineWidth = Math.max(1.5, 4 * s);
        ctx.beginPath(); ctx.moveTo(-14 * s, -6 * s); ctx.lineTo(14 * s, -6 * s); ctx.lineTo(0, 22 * s); ctx.closePath();
        ctx.fill(); ctx.stroke(); ctx.restore();
      } else if (["wolf", "werewolf", "bear", "kitsune", "cat"].includes(species)) {
        const [sxM2, syM2] = rotPt(hx, hy + 20 * s, hx, hy, eyeAng);
        ctx.save(); ctx.translate(sxM2, syM2); ctx.rotate(eyeAng);
        ctx.fillStyle = accentCol; ctx.strokeStyle = INK; ctx.lineWidth = Math.max(1.2, 3.5 * s);
        ctx.beginPath(); ctx.ellipse(0, 0, 24 * s, 16 * s, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.fillStyle = INK; ctx.beginPath(); ctx.ellipse(0, -6 * s, 9 * s, 6 * s, 0, 0, Math.PI * 2); ctx.fill();
        ctx.restore();
      }

      [-1, 1].forEach((side) => {
        const isFar = (sideDir > 0 && side < 0) || (sideDir < 0 && side > 0);
        const scE = isFar ? 0.72 : 1.0;
        const eyeOffsetX = sideDir !== 0 ? (isFar ? -sideDir * 15 * s : sideDir * 14 * s) : side * 17 * s;
        const [ex, ey] = rotPt(hx + faceShift + eyeOffsetX, hy - 2 * s, hx, hy, eyeAng);
        if (hasEyeBags) {
          ctx.strokeStyle = "rgba(88,72,128,0.82)";
          ctx.lineWidth = Math.max(1.5, 4.2 * s);
          ctx.beginPath();
          ctx.arc(ex, ey + 6 * s, 12 * s * scE, 0.1 * Math.PI, 0.9 * Math.PI);
          ctx.stroke();
        }
        if (em === "blink") {
          ctx.strokeStyle = INK;
          ctx.lineWidth = Math.max(1.5, 4.5 * s);
          ctx.beginPath();
          ctx.moveTo(ex - 11 * s * scE, ey);
          ctx.lineTo(ex + 11 * s * scE, ey);
          ctx.stroke();
        } else if (em === "closed_tight") {
          const sz = 9 * s * scE;
          ctx.strokeStyle = INK;
          ctx.lineWidth = Math.max(1.5, 4.2 * s);
          ctx.beginPath();
          if (side < 0) {
            ctx.moveTo(ex - sz, ey - 5 * s); ctx.lineTo(ex + sz * 0.7, ey); ctx.lineTo(ex - sz, ey + 5 * s);
          } else {
            ctx.moveTo(ex + sz, ey - 5 * s); ctx.lineTo(ex - sz * 0.7, ey); ctx.lineTo(ex + sz, ey + 5 * s);
          }
          ctx.stroke();
        } else if (em === "wide") {
          const er = 13.5 * s * scE;
          ctx.fillStyle = "#ffffff";
          ctx.strokeStyle = INK;
          ctx.lineWidth = Math.max(1.5, 3.8 * s);
          ctx.beginPath();
          ctx.ellipse(ex, ey, er, er * 1.16, eyeAng, 0, Math.PI * 2);
          ctx.fill();
          ctx.stroke();
          if (hasBloodshot) {
            ctx.strokeStyle = "rgba(220,38,38,0.85)";
            ctx.lineWidth = Math.max(1.0, 2.2 * s);
            ctx.beginPath();
            ctx.moveTo(ex - er * 0.85, ey - 3 * s); ctx.lineTo(ex - 4 * s, ey);
            ctx.moveTo(ex + er * 0.85, ey + 3 * s); ctx.lineTo(ex + 4 * s, ey + 1 * s);
            ctx.stroke();
          }
          ctx.fillStyle = INK;
          ctx.beginPath();
          ctx.arc(ex, ey, 6.5 * s * scE, 0, Math.PI * 2);
          ctx.fill();
          ctx.fillStyle = "#ffffff";
          ctx.beginPath();
          ctx.arc(ex - 1.5 * s, ey - 2 * s, 2.2 * s, 0, Math.PI * 2);
          ctx.fill();
        } else if (em === "dizzy") {
          const sz = 9.5 * s * scE;
          ctx.strokeStyle = INK;
          ctx.lineWidth = Math.max(1.5, 4.2 * s);
          ctx.beginPath();
          ctx.moveTo(ex - sz, ey - sz); ctx.lineTo(ex + sz, ey + sz);
          ctx.moveTo(ex - sz, ey + sz); ctx.lineTo(ex + sz, ey - sz);
          ctx.stroke();
        } else if (em === "happy") {
          const er = 11.5 * s * scE;
          ctx.strokeStyle = INK;
          ctx.lineWidth = Math.max(1.5, 4.5 * s);
          ctx.beginPath();
          ctx.arc(ex, ey, er, Math.PI * 1.05, Math.PI * 1.95);
          ctx.stroke();
        } else if (eyeStyle === "dot") {
          ctx.fillStyle = INK;
          ctx.beginPath();
          ctx.arc(ex, ey, 6.5 * s * scE, 0, Math.PI * 2);
          ctx.fill();
        } else {
          const er = 9 * s * scE;
          ctx.fillStyle = INK;
          ctx.beginPath();
          ctx.ellipse(ex, ey, er, er * 1.22, eyeAng, 0, Math.PI * 2);
          ctx.fill();
          ctx.fillStyle = "#ffffff";
          ctx.beginPath();
          ctx.arc(ex - 1 * s, ey - 3 * s, 2.5 * s, 0, Math.PI * 2);
          ctx.fill();
        }

        const browY = bm !== "shocked" ? -22 * s : -29 * s;
        let inDy = 0, outDy = 0;
        if (bm === "angry") { inDy = 5 * s; outDy = -4 * s; }
        else if (bm === "worried") { inDy = -5 * s; outDy = 5 * s; }
        else if (bm === "shocked" || bm === "happy") { inDy = -4 * s; outDy = -2 * s; }
        const browInX = sideDir !== 0 ? eyeOffsetX - side * 9 * s * scE : side * 8 * s * scE;
        const browOutX = sideDir !== 0 ? eyeOffsetX + side * 11 * s * scE : side * 28 * s * scE;
        const bIn = rotPt(hx + faceShift + browInX, hy + browY + inDy, hx, hy, eyeAng);
        const bOut = rotPt(hx + faceShift + browOutX, hy + browY + outDy, hx, hy, eyeAng);
        drawCapsule(ctx, bIn, bOut, Math.max(1.5, 5.5 * s), INK, null, 0);
      });

      if (pose.mouthMode && pose.mouthMode !== "none") {
        const mouthOffsetX = sideDir !== 0 ? faceShift + sideDir * 3 * s : faceShift;
        const [mx, my] = rotPt(hx + mouthOffsetX, hy + 25 * s, hx, hy, eyeAng);
        ctx.strokeStyle = INK;
        ctx.lineWidth = Math.max(1.8, 3.8 * s);
        if (pose.mouthMode === "smile") {
          ctx.beginPath(); ctx.arc(mx, my - 3 * s, 13 * s, 0.15 * Math.PI, 0.85 * Math.PI); ctx.stroke();
        } else if (pose.mouthMode === "sad_arc") {
          ctx.beginPath(); ctx.arc(mx, my + 10 * s, 12 * s, 1.15 * Math.PI, 1.85 * Math.PI); ctx.stroke();
        } else if (pose.mouthMode === "open_shock") {
          ctx.fillStyle = "#2a121c"; ctx.beginPath(); ctx.ellipse(mx, my, 9 * s, 11 * s, eyeAng, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        } else if (pose.mouthMode === "scream_wide") {
          ctx.fillStyle = "#a02030"; ctx.beginPath(); ctx.rect(mx - 14 * s, my - 10 * s, 28 * s, 22 * s); ctx.fill(); ctx.stroke();
        } else if (pose.mouthMode === "grit_angry") {
          ctx.fillStyle = "#ffffff"; ctx.beginPath(); ctx.rect(mx - 14 * s, my - 5 * s, 28 * s, 11 * s); ctx.fill(); ctx.stroke();
        } else if (pose.mouthMode === "talk_pulse" || pose.mouthMode === "chew") {
          const oh = 2 + 5 * Math.abs(Math.sin(t * 10));
          ctx.fillStyle = "#2a121c"; ctx.beginPath(); ctx.ellipse(mx, my, 10 * s, oh * s, eyeAng, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        } else {
          ctx.beginPath(); ctx.moveTo(mx - 11 * s, my); ctx.lineTo(mx + 11 * s, my); ctx.stroke();
        }
      }
      if (hasPhoneGlow) {
        ctx.fillStyle = "rgba(56,189,248,0.22)";
        ctx.beginPath();
        ctx.ellipse(hx + 10 * s, hy + 8 * s, headR * 0.85, headR * 0.72, eyeAng, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    // 6b. Front Bone Sockets (head_top, face_front, hand_dynamic)
    if (rigAtt.head_top) {
      const [htx, hty] = rotPt(hx, hy - headR * 0.95, hx, hy, eyeAng);
      drawSocket(rigAtt.head_top, htx, hty, 78 * s, (eyeAng * 180) / Math.PI, false);
    }
    if (rigAtt.face_front) {
      drawSocket(rigAtt.face_front, hx, hy + 4 * s, 68 * s, (eyeAng * 180) / Math.PI, false);
    }
    if (rigAtt.hand_dynamic) {
      drawSocket(rigAtt.hand_dynamic, rHandP[0], rHandP[1] - 10 * s, 68 * s, -15, false);
    }

    // 7. Accessories
    ctx.save();
    ctx.translate(hx, hy);
    ctx.rotate(eyeAng);
    if (accessory === "glasses") {
      ctx.fillStyle = "rgba(15,23,42,0.78)";
      ctx.strokeStyle = INK;
      ctx.lineWidth = Math.max(1.5, 4 * s);
      drawRoundedRect(ctx, -36 * s, -15 * s, 30 * s, 22 * s, 4 * s, "rgba(15,23,42,0.8)", INK, Math.max(1.5, 3.5 * s));
      drawRoundedRect(ctx, 6 * s, -15 * s, 30 * s, 22 * s, 4 * s, "rgba(15,23,42,0.8)", INK, Math.max(1.5, 3.5 * s));
      ctx.beginPath();
      ctx.moveTo(-6 * s, -6 * s);
      ctx.lineTo(6 * s, -6 * s);
      ctx.stroke();
    } else if (accessory === "headband") {
      drawRoundedRect(ctx, -58 * s, -44 * s, 116 * s, 18 * s, 6 * s, hoodieBase, INK, Math.max(1.5, 4 * s));
    } else if (accessory === "crown") {
      ctx.fillStyle = "#facc15";
      ctx.strokeStyle = INK;
      ctx.lineWidth = Math.max(1.5, 4 * s);
      ctx.beginPath();
      ctx.moveTo(-36 * s, -46 * s);
      ctx.lineTo(-42 * s, -84 * s);
      ctx.lineTo(-16 * s, -62 * s);
      ctx.lineTo(0, -92 * s);
      ctx.lineTo(16 * s, -62 * s);
      ctx.lineTo(42 * s, -84 * s);
      ctx.lineTo(36 * s, -46 * s);
      ctx.closePath();
      ctx.fill();
      ctx.stroke();
    } else if (accessory === "cap") {
      ctx.fillStyle = hoodieBase;
      ctx.strokeStyle = INK;
      ctx.lineWidth = Math.max(1.5, 4 * s);
      ctx.beginPath();
      ctx.arc(0, -24 * s, 58 * s, Math.PI, 0);
      ctx.closePath();
      ctx.fill();
      ctx.stroke();
      drawRoundedRect(ctx, -18 * s, -32 * s, 96 * s, 13 * s, 6 * s, hoodieDark, INK, Math.max(1.5, 3.5 * s));
    }
    ctx.restore();

    // 8. Action FX
    const fx = pose.fx;
    if (fx === "shock_lines" || fx === "mind_bolts") {
      const pulse = 1.0 + 0.18 * Math.sin(t * 18.0);
      const count = fx === "mind_bolts" ? 7 : 5;
      const col = fx === "mind_bolts" ? "#38bdf8" : "#ffe032";
      for (let k = 0; k < count; k++) {
        const a = -2.6 + k * (fx === "mind_bolts" ? 0.38 : 0.45);
        const r1 = headR * 1.24 * pulse;
        const r2 = headR * 1.62 * pulse;
        drawCapsule(ctx, [hx + Math.cos(a) * r1, hy + Math.sin(a) * r1], [hx + Math.cos(a) * r2, hy + Math.sin(a) * r2], Math.max(1.5, 5 * s), col, INK, Math.max(1, 3 * s));
      }
    } else if (fx === "idea_bulb") {
      const bx = hx + 62 * s, by = hy - 88 * s + 6 * Math.sin(t * 6.0);
      const br = 23 * s;
      ctx.fillStyle = "rgba(255,232,65,0.34)";
      ctx.beginPath();
      ctx.arc(bx, by, br * 1.5, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = "#ffe837";
      ctx.strokeStyle = INK;
      ctx.lineWidth = Math.max(1.5, 4 * s);
      ctx.beginPath();
      ctx.arc(bx, by, br, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
    } else if (fx === "stomach_rumble") {
      const belly = tr(0, -45);
      ctx.strokeStyle = "#f97316";
      ctx.lineWidth = Math.max(1.5, 4 * s);
      for (let k = -1; k <= 1; k += 2) {
        const off = 58 * s + 6 * Math.sin(t * 18);
        ctx.beginPath();
        ctx.arc(belly[0] + k * off, belly[1], 18 * s, k < 0 ? 2.2 : -0.9, k < 0 ? 4.0 : 0.9);
        ctx.stroke();
      }
    } else if (fx === "sweat_drop") {
      const dropY = hy - 34 * s + ((t * 45) % 28) * s;
      ctx.fillStyle = "#38bdf8";
      ctx.strokeStyle = INK;
      ctx.lineWidth = Math.max(1, 2.5 * s);
      ctx.beginPath();
      ctx.arc(hx + 56 * s, dropY, 7 * s, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
    } else if (fx === "ice_crystals") {
      ctx.fillStyle = "rgba(186,230,253,0.85)";
      for (let k = 0; k < 5; k++) {
        const cx = hx + Math.cos(k * 1.3 + t) * 84 * s;
        const cy = hy + Math.sin(k * 1.7 + t) * 72 * s;
        ctx.fillRect(cx - 4 * s, cy - 4 * s, 8 * s, 8 * s);
      }
    } else if (fx === "confetti_sparks") {
      const cols = ["#facc15", "#22c55e", "#38bdf8", "#f43f5e"];
      for (let k = 0; k < 8; k++) {
        const a = k * 0.78 + t * 1.8;
        const rad = (82 + ((t * 50 + k * 23) % 45)) * s;
        ctx.fillStyle = cols[k % cols.length];
        ctx.fillRect(hx + Math.cos(a) * rad - 4 * s, hy - 20 * s + Math.sin(a) * rad - 4 * s, 8 * s, 8 * s);
      }
    } else if (fx === "speed_lines") {
      for (let k = 0; k < 4; k++) {
        const ly = hipY - 110 * s + k * 65 * s;
        const lx = hipX - 110 * s - ((t * 420 + k * 55) % 90) * s;
        drawCapsule(ctx, [lx - 60 * s, ly], [lx, ly], Math.max(1.5, 4 * s), "rgba(255,255,255,0.75)", null, 0);
      }
    } else if (fx === "speed_lines_up") {
      for (let k = 0; k < 5; k++) {
        const lx = hipX - 95 * s + k * 48 * s;
        const ly = hipY + 80 * s + ((t * 360 + k * 45) % 95) * s;
        drawCapsule(ctx, [lx, ly - 55 * s], [lx, ly], Math.max(1.5, 4 * s), "rgba(255,255,255,0.75)", null, 0);
      }
    } else if (fx === "speed_lines_fall") {
      for (let k = 0; k < 7; k++) {
        const lx = hipX - 135 * s + k * 45 * s;
        const ly = hipY + 140 * s - ((t * 720 + k * 65) % 260) * s;
        drawCapsule(ctx, [lx, ly], [lx, ly - 95 * s], Math.max(1.5, 4 * s), "rgba(255,255,255,0.82)", null, 0);
      }
    } else if (fx === "impact_dust") {
      const age = Math.max(0, t - 1.28);
      if (age < 1.2) {
        const alpha = 0.8 * (1 - age / 1.2);
        ctx.fillStyle = `rgba(240,242,248,${alpha.toFixed(2)})`;
        for (const k of [-1, 1]) {
          for (let sub = 0; sub < 2; sub++) {
            const px = hipX + k * (42 + sub * 28 + age * 105) * s;
            const py = hipY + (22 - sub * 14 - age * 28) * s;
            const pr = (26 - sub * 6 + age * 22) * s;
            ctx.beginPath();
            ctx.arc(px, py, pr, 0, Math.PI * 2);
            ctx.fill();
          }
        }
      }
    }
  }

  // ── 2. STATIC VECTOR BACKDROP CACHE + 12 WORLD THEMES ─────────────────────
  const bgLayerCache = new Map();
  const imgBitmapCache = new Map();
  const rigManifestCache = new Map();

  function getCachedRigManifest(url, onLoaded) {
    if (!url) return null;
    const hit = rigManifestCache.get(url);
    if (hit) return hit.ready ? hit.data : null;
    const rec = { ready: false, data: null };
    rigManifestCache.set(url, rec);
    fetch(url)
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (data) {
          rec.ready = true;
          rec.data = data;
          if (onLoaded) onLoaded();
        }
      })
      .catch(() => {
        rec.ready = false;
      });
    return null;
  }

  function getCachedImage(url, onLoaded) {
    if (!url) return null;
    const hit = imgBitmapCache.get(url);
    if (hit) return hit.ready ? hit.img : null;
    const rec = { ready: false, img: null };
    imgBitmapCache.set(url, rec);
    const img = new Image();
    img.crossOrigin = "anonymous";
    img.onload = () => {
      rec.ready = true;
      rec.img = img;
      if (onLoaded) onLoaded();
    };
    img.onerror = () => {
      rec.ready = false;
    };
    img.src = url;
    return null;
  }

  function makeVGrad(ctx, W, H, cTop, cMid, cBot, split = 0.68) {
    const g = ctx.createLinearGradient(0, 0, 0, H);
    g.addColorStop(0, cTop);
    g.addColorStop(split, cMid);
    g.addColorStop(1, cBot);
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, W, H);
  }

  function box(ctx, cx, cy, w, h, fill, lw = 2, hi = null, sh = null) {
    const x = cx - w / 2, y = cy - h / 2;
    ctx.fillStyle = fill;
    ctx.fillRect(x, y, w, h);
    if (hi) {
      ctx.fillStyle = hi;
      ctx.fillRect(x, y, w, h * 0.22);
    }
    if (sh) {
      ctx.fillStyle = sh;
      ctx.fillRect(x, y + h * 0.78, w, h * 0.22);
    }
    if (lw > 0) {
      ctx.strokeStyle = INK;
      ctx.lineWidth = lw;
      ctx.strokeRect(x, y, w, h);
    }
  }

  function cloud(ctx, cx, cy, s) {
    const blobs = [[-58, 10, 42], [-16, -15, 56], [36, -7, 48], [74, 12, 37], [10, 16, 45]];
    ctx.fillStyle = INK;
    blobs.forEach(([bx, by, br]) => {
      ctx.beginPath();
      ctx.arc(cx + bx * s, cy + by * s, (br + 5) * s, 0, Math.PI * 2);
      ctx.fill();
    });
    ctx.fillStyle = "#d6e4f8";
    blobs.forEach(([bx, by, br]) => {
      ctx.beginPath();
      ctx.arc(cx + bx * s, cy + by * s, br * s, 0, Math.PI * 2);
      ctx.fill();
    });
    ctx.fillStyle = "#f8fbff";
    blobs.forEach(([bx, by, br]) => {
      ctx.beginPath();
      ctx.arc(cx + bx * s, cy + (by - 4) * s, br * 0.9 * s, 0, Math.PI * 2);
      ctx.fill();
    });
  }

  function drawStaticWorldTheme(ctx, W, H, theme) {
    const s = W / 1080.0;
    const lw = Math.max(1.2, 6 * s);
    const floorY = H * 0.76;

    if (theme === "bedroom_night") {
      makeVGrad(ctx, W, H, "#121634", "#222a56", "#34242c", 0.74);
      ctx.strokeStyle = "#1c2248";
      ctx.lineWidth = Math.max(1, 3 * s);
      for (let x = 90 * s; x < W; x += 180 * s) {
        ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, floorY); ctx.stroke();
      }
      box(ctx, W * 0.24, H * 0.26, 155 * s, 205 * s, "#2c3a6c", lw, "#4e6cb6");
      box(ctx, W / 2, floorY + (H - floorY) / 2, W + 4, H - floorY, "#4e3026", lw);
      const wx = W * 0.70, wy = H * 0.28, ww = 265 * s, wh = 345 * s;
      box(ctx, wx, wy, ww, wh, "#0e1430", lw, "#1c2e60");
      ctx.fillStyle = "#fff6b2";
      ctx.beginPath(); ctx.arc(wx + 42 * s, wy - 72 * s, 34 * s, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = "#0e1430";
      ctx.beginPath(); ctx.arc(wx + 55 * s, wy - 80 * s, 28 * s, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = "rgba(145,195,255,0.14)";
      ctx.beginPath();
      ctx.moveTo(wx - ww * 0.48, wy + wh * 0.48);
      ctx.lineTo(wx + ww * 0.48, wy + wh * 0.48);
      ctx.lineTo(W * 0.36, floorY + 140 * s);
      ctx.lineTo(W * 0.02, floorY + 140 * s);
      ctx.closePath();
      ctx.fill();
      const bx = W * 0.29, by = floorY - 46 * s;
      box(ctx, bx - 138 * s, by - 50 * s, 38 * s, 170 * s, "#7a4830", lw, "#9e6244");
      box(ctx, bx, by, 296 * s, 74 * s, "#eef2fc", lw, null, "#cad2e4");
      box(ctx, bx + 34 * s, by + 4 * s, 218 * s, 76 * s, "#da2e44", lw, "#f8566a");
      box(ctx, W * 0.81, floorY - 68 * s, 154 * s, 138 * s, "#70422c", lw, "#945c40");
    } else if (theme === "city_street") {
      makeVGrad(ctx, W, H, "#2a8aee", "#7ac6fc", "#e4f0fc", 0.68);
      [[0.12, 680, 170], [0.32, 790, 195], [0.56, 720, 180], [0.82, 830, 205]].forEach(([fxr, fh, fw]) => {
        ctx.fillStyle = "#94c0e8";
        ctx.fillRect(W * fxr - fw * 0.5 * s, floorY - fh * s, fw * s, fh * s);
      });
      cloud(ctx, W * 0.25, H * 0.14, s * 0.9);
      cloud(ctx, W * 0.78, H * 0.20, s * 0.75);
      [
        [0.09, 460, 195, "#768ec4", "#94aede"],
        [0.29, 590, 215, "#e89260", "#fcb284"],
        [0.53, 510, 220, "#58a8b0", "#7ccad0"],
        [0.77, 630, 225, "#7c88bc", "#9ca8da"],
      ].forEach(([bxr, bh, bw, bc, hc]) => {
        box(ctx, W * bxr, floorY - (bh * s) / 2 - 40 * s, bw * s, bh * s, bc, lw, hc);
      });
      box(ctx, W / 2, floorY - 16 * s, W + 10, 62 * s, "#d8deea", lw, "#f0f4fc");
      box(ctx, W / 2, floorY + (H - floorY) / 2 + 12 * s, W + 10, H - floorY, "#2e3444", lw);
    } else if (theme === "sky_clouds") {
      makeVGrad(ctx, W, H, "#1c6ae0", "#58b2fc", "#ffe2b6", 0.64);
      ctx.fillStyle = "#fff6a8";
      ctx.beginPath(); ctx.arc(W * 0.80, H * 0.16, 76 * s, 0, Math.PI * 2); ctx.fill();
      cloud(ctx, W * 0.20, H * 0.20, s * 1.0);
      cloud(ctx, W * 0.76, H * 0.42, s * 0.9);
      cloud(ctx, W * 0.30, H * 0.70, s * 1.15);
    } else if (theme === "outer_space") {
      makeVGrad(ctx, W, H, "#080a1a", "#121636", "#183a6c", 0.72);
      ctx.fillStyle = "#fff8d2";
      for (let i = 0; i < 28; i++) {
        ctx.beginPath();
        ctx.arc(((i * 197) % 1040 + 20) * s, ((i * 313) % 1840 + 40) * s, (2.5 + (i % 3)) * s, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.fillStyle = "#4cacff";
      ctx.beginPath(); ctx.arc(W * 0.5, H * 1.02, 565 * s, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = "#207eec";
      ctx.strokeStyle = INK;
      ctx.lineWidth = lw;
      ctx.beginPath(); ctx.arc(W * 0.5, H * 1.02, 540 * s, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      ctx.fillStyle = "#44ce74";
      ctx.beginPath(); ctx.ellipse(W * 0.42, H * 0.85, 130 * s, 75 * s, 0.2, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    } else if (theme === "work_office") {
      makeVGrad(ctx, W, H, "#ccdaee", "#e4ecf8", "#8e664a", 0.76);
      box(ctx, W / 2, floorY + (H - floorY) / 2, W + 4, H - floorY, "#946a4e", lw);
      ctx.fillStyle = "#ffffff";
      ctx.strokeStyle = INK;
      ctx.lineWidth = lw;
      ctx.beginPath(); ctx.arc(W * 0.78, H * 0.22, 68 * s, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      box(ctx, W * 0.5, floorY - 52 * s, 580 * s, 34 * s, "#c48a58", lw, "#e2ac7a");
      box(ctx, W * 0.28, floorY - 6 * s, 28 * s, 115 * s, "#565c70", lw);
      box(ctx, W * 0.72, floorY - 6 * s, 28 * s, 115 * s, "#565c70", lw);
      box(ctx, W * 0.70, floorY - 140 * s, 182 * s, 124 * s, "#22283a", lw);
      box(ctx, W * 0.70, floorY - 140 * s, 150 * s, 94 * s, "#48d4ff", Math.max(1, lw * 0.5));
    } else if (theme === "science_lab") {
      makeVGrad(ctx, W, H, "#0e1a2c", "#18304c", "#22344a", 0.75);
      box(ctx, W / 2, floorY + (H - floorY) / 2, W + 4, H - floorY, "#28384e", lw);
      box(ctx, W * 0.5, H * 0.30, 630 * s, 345 * s, "#126088", lw, "#38c6ec");
      box(ctx, W * 0.16, floorY - 140 * s, 88 * s, 264 * s, "#44ec8a", lw, "#c4ffe0");
      box(ctx, W * 0.84, floorY - 140 * s, 88 * s, 264 * s, "#c45cff", lw, "#f0d4ff");
    } else if (theme === "nature_park") {
      makeVGrad(ctx, W, H, "#3a9ef8", "#9cdeff", "#60c660", 0.74);
      cloud(ctx, W * 0.25, H * 0.16, s);
      cloud(ctx, W * 0.75, H * 0.22, s * 0.85);
      ctx.fillStyle = "#58c45e";
      ctx.strokeStyle = INK;
      ctx.lineWidth = lw;
      ctx.beginPath(); ctx.ellipse(W * 0.25, floorY, W * 0.55, 190 * s, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      box(ctx, W / 2, floorY + (H - floorY) / 2, W + 4, H - floorY, "#66ce62", lw);
      [0.16, 0.85].forEach((txr) => {
        const tx = W * txr;
        box(ctx, tx, floorY - 75 * s, 38 * s, 150 * s, "#7a4a2e", lw);
        ctx.fillStyle = "#36ae4c";
        ctx.beginPath(); ctx.arc(tx, floorY - 175 * s, 78 * s, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      });
    } else if (theme === "kitchen_fridge") {
      makeVGrad(ctx, W, H, "#e2ecf6", "#cedce8", "#b0bccd", 0.74);
      box(ctx, W / 2, floorY + (H - floorY) / 2, W + 4, H - floorY, "#eef2f8", lw);
      box(ctx, W * 0.30, floorY - 125 * s, 540 * s, 240 * s, "#b87e52", lw);
      box(ctx, W * 0.78, floorY - 280 * s, 280 * s, 550 * s, "#eef4fc", lw, "#ffffff");
      box(ctx, W * 0.78, floorY - 320 * s, 224 * s, 300 * s, "#bfe8ff", lw);
    } else if (theme === "hospital_room") {
      makeVGrad(ctx, W, H, "#e0f2f8", "#cce6f0", "#a8c8d6", 0.74);
      box(ctx, W / 2, floorY + (H - floorY) / 2, W + 4, H - floorY, "#c4d6e0", lw);
      box(ctx, W * 0.28, floorY - 105 * s, 310 * s, 96 * s, "#f2f8ff", lw);
      box(ctx, W * 0.84, floorY - 245 * s, 200 * s, 145 * s, "#262e3e", lw);
      box(ctx, W * 0.84, floorY - 245 * s, 166 * s, 108 * s, "#0c1822", lw);
    } else if (theme === "school_classroom") {
      makeVGrad(ctx, W, H, "#ece2cc", "#ded0b6", "#a87a52", 0.75);
      box(ctx, W / 2, floorY + (H - floorY) / 2, W + 4, H - floorY, "#b08056", lw);
      box(ctx, W * 0.50, H * 0.28, 740 * s, 330 * s, "#986238", lw);
      box(ctx, W * 0.50, H * 0.28, 690 * s, 286 * s, "#225c44", lw);
    } else if (theme === "bathroom_mirror") {
      makeVGrad(ctx, W, H, "#cee8f4", "#badcec", "#92b8ce", 0.74);
      box(ctx, W / 2, floorY + (H - floorY) / 2, W + 4, H - floorY, "#d6e4ee", lw);
      box(ctx, W * 0.50, floorY - 108 * s, 410 * s, 210 * s, "#eef4fc", lw);
      ctx.fillStyle = "#c4eeff"; ctx.strokeStyle = INK; ctx.lineWidth = lw;
      ctx.beginPath(); ctx.ellipse(W * 0.50, H * 0.30, 175 * s, 215 * s, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    } else if (theme === "dining_room") {
      makeVGrad(ctx, W, H, "#f5e3cc", "#ead0b2", "#8e5838", 0.75);
      box(ctx, W / 2, floorY + (H - floorY) / 2, W + 4, H - floorY, "#945b3b", lw);
      box(ctx, W * 0.26, H * 0.25, 190 * s, 145 * s, "#e4b27d", lw, "#fff3dc");
      box(ctx, W * 0.72, H * 0.26, 220 * s, 260 * s, "#87cefa", lw, "#e0f4ff");
      box(ctx, W * 0.5, floorY - 72 * s, 540 * s, 34 * s, "#a4603a", lw, "#c97d50");
      box(ctx, W * 0.30, floorY - 6 * s, 26 * s, 115 * s, "#754126", lw);
      box(ctx, W * 0.70, floorY - 6 * s, 26 * s, 115 * s, "#754126", lw);
      ctx.fillStyle = "#ffffff";
      ctx.strokeStyle = INK;
      ctx.lineWidth = lw;
      ctx.beginPath(); ctx.ellipse(W * 0.50, floorY - 96 * s, 82 * s, 18 * s, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    } else if (theme === "supermarket_pizza") {
      makeVGrad(ctx, W, H, "#fff2dc", "#f4d7b2", "#4b5563", 0.75);
      box(ctx, W * 0.5, H * 0.14, 520 * s, 110 * s, "#dc2626", lw, "#f87171");
      box(ctx, W * 0.18, floorY - 180 * s, 230 * s, 340 * s, "#334155", lw, "#64748b");
      box(ctx, W * 0.82, floorY - 180 * s, 230 * s, 340 * s, "#334155", lw, "#64748b");
      box(ctx, W * 0.50, floorY - 56 * s, 420 * s, 112 * s, "#fbbf24", lw, "#fde68a");
      box(ctx, W / 2, floorY + (H - floorY) / 2, W + 4, H - floorY, "#e5e7eb", lw);
    } else if (theme === "desert_heat") {
      makeVGrad(ctx, W, H, "#f97316", "#fdba74", "#d97706", 0.65);
      ctx.fillStyle = "#fef08a";
      ctx.beginPath(); ctx.arc(W * 0.76, H * 0.18, 92 * s, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = "#ea8d38";
      ctx.strokeStyle = INK;
      ctx.lineWidth = lw;
      ctx.beginPath(); ctx.ellipse(W * 0.28, floorY + 20 * s, W * 0.6, 175 * s, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      box(ctx, W / 2, floorY + (H - floorY) / 2, W + 4, H - floorY, "#f59e0b", lw);
      box(ctx, W * 0.18, floorY - 95 * s, 44 * s, 190 * s, "#16a34a", lw, "#4ade80");
      box(ctx, W * 0.84, floorY - 75 * s, 38 * s, 150 * s, "#15803d", lw, "#4ade80");
    } else if (theme === "underground_bunker") {
      makeVGrad(ctx, W, H, "#1f242d", "#2c3340", "#181c24", 0.75);
      box(ctx, W / 2, floorY + (H - floorY) / 2, W + 4, H - floorY, "#262b35", lw);
      box(ctx, W * 0.5, floorY - 210 * s, 440 * s, 420 * s, "#3f4756", lw, "#64748b");
      ctx.fillStyle = "#ef4444";
      ctx.beginPath(); ctx.arc(W * 0.5, H * 0.15, 34 * s, 0, Math.PI * 2); ctx.fill();
      box(ctx, W * 0.5, floorY - 12 * s, W + 4, 28 * s, "#eab308", lw);
    } else {
      // dramatic_void
      makeVGrad(ctx, W, H, "#0a0c16", "#121626", "#1a1e32", 0.75);
      box(ctx, W / 2, floorY + (H - floorY) / 2, W + 4, H - floorY, "#181c2e", lw);
      ctx.fillStyle = "rgba(255,232,120,0.16)";
      ctx.beginPath();
      ctx.moveTo(W * 0.5 - 75 * s, 0);
      ctx.lineTo(W * 0.5 + 75 * s, 0);
      ctx.lineTo(W * 0.5 + 300 * s, floorY + 70 * s);
      ctx.lineTo(W * 0.5 - 300 * s, floorY + 70 * s);
      ctx.closePath();
      ctx.fill();
    }
  }

  function getStaticBackdrop(theme, W, H) {
    const key = `${theme}:${W}x${H}`;
    if (bgLayerCache.has(key)) return bgLayerCache.get(key);
    const off = document.createElement("canvas");
    off.width = W;
    off.height = H;
    const octx = off.getContext("2d");
    drawStaticWorldTheme(octx, W, H, theme);
    bgLayerCache.set(key, off);
    return off;
  }

  function drawPhysicsAndParticles(ctx, W, H, physics, t, actorX) {
    const s = W / 1080.0;
    const effT = physics === "time_freeze" ? 0.35 : t;

    // Subtle floating dust motes
    ctx.fillStyle = "rgba(255,255,255,0.28)";
    for (let i = 0; i < 10; i++) {
      const px = (((i * 173 + effT * 24 * (1 + (i % 3))) % 1040) + 20) * s;
      const py = (((i * 293 - effT * 32 * (1 + (i % 2))) % 1820) + 50) * s;
      const pr = (3 + (i % 3) * 2) * s;
      ctx.beginPath();
      ctx.arc(px, py, pr, 0, Math.PI * 2);
      ctx.fill();
    }

    if (physics === "time_freeze") {
      ctx.fillStyle = "rgba(56,208,255,0.14)";
      ctx.fillRect(0, 0, W, H);
      ctx.fillStyle = "rgba(200,248,255,0.75)";
      for (let k = 0; k < 7; k++) {
        const fx = ((k * 137 + 80) % 960 + 60) * s;
        const fy = ((k * 229 + 140) % 1300 + 120) * s;
        const r = 14 * s;
        ctx.beginPath();
        ctx.moveTo(fx, fy - r); ctx.lineTo(fx + r * 0.7, fy);
        ctx.lineTo(fx, fy + r); ctx.lineTo(fx - r * 0.7, fy);
        ctx.closePath(); ctx.fill();
      }
    } else if (physics === "spotlight_twist") {
      ctx.fillStyle = "rgba(8,10,22,0.22)";
      ctx.fillRect(0, 0, W, H);
      const ax = actorX * W;
      ctx.fillStyle = "rgba(255,242,165,0.14)";
      ctx.beginPath();
      ctx.moveTo(ax - 95 * s, 0); ctx.lineTo(ax + 95 * s, 0);
      ctx.lineTo(ax + 310 * s, H); ctx.lineTo(ax - 310 * s, H);
      ctx.closePath(); ctx.fill();
    } else if (physics === "chaos_storm") {
      ctx.fillStyle = "rgba(239,68,68,0.08)";
      ctx.fillRect(0, 0, W, H);
    }
  }

  const INDOOR_THEMES = new Set([
    "bedroom_night", "living_room", "kitchen_fridge", "dining_room", "work_office",
    "science_lab", "hospital_room", "school_classroom", "bathroom_mirror",
    "bathroom_bathtub", "flooded_room", "elevator_cabin",
    "underground_bunker", "supermarket_pizza", "gym_fitness", "subway_train",
    "human_body_inside", "inside_brain", "bloodstream", "stomach_interior", "lungs_airway", "cellular_micro",
    "bank_vault", "courtroom_trial", "airplane_cabin", "server_datacenter",
    "haunted_mansion", "pitch_black_void",
  ]);

  const WORLD_STAGE_PROFILES = {
    inside_brain:      { floorY: 0.78, rim: "rgba(167,139,250,0.45)", fgRing: "rgba(67,56,202,0.34)" },
    bloodstream:       { floorY: 0.77, rim: "rgba(248,113,113,0.45)", fgRing: "rgba(127,29,29,0.38)" },
    human_body_inside: { floorY: 0.77, rim: "rgba(248,113,113,0.42)", fgRing: "rgba(127,29,29,0.36)" },
    stomach_interior:  { floorY: 0.77, rim: "rgba(163,230,53,0.45)",  fgRing: "rgba(136,19,55,0.38)" },
    lungs_airway:      { floorY: 0.76, rim: "rgba(251,146,160,0.38)", fgRing: "rgba(159,18,57,0.34)" },
    living_room:       { floorY: 0.76, rim: "rgba(250,204,21,0.20)",  fgRing: null },
    cellular_micro:    { floorY: 0.79, rim: "rgba(45,212,191,0.45)",  fgRing: "rgba(19,78,74,0.38)" },
    volcano_lava:      { floorY: 0.76, rim: "rgba(251,146,60,0.48)",  fgRing: "rgba(124,45,18,0.32)" },
    underwater_ocean:  { floorY: 0.76, rim: "rgba(56,189,248,0.42)",  fgRing: "rgba(12,74,110,0.34)" },
    cyberpunk_alley:   { floorY: 0.76, rim: "rgba(236,72,153,0.44)",  fgRing: "rgba(49,16,66,0.34)" },
    science_lab:       { floorY: 0.75, rim: "rgba(34,211,238,0.34)",  fgRing: "rgba(15,23,42,0.28)" },
    hospital_room:     { floorY: 0.75, rim: "rgba(186,230,253,0.28)", fgRing: "rgba(15,23,42,0.24)" },
    arctic_snow:       { floorY: 0.76, rim: "rgba(224,242,254,0.36)", fgRing: "rgba(14,116,144,0.26)" },
    outer_space:       { floorY: 0.74, rim: "rgba(125,211,252,0.40)", fgRing: "rgba(6,9,25,0.34)" },
    haunted_mansion:   { floorY: 0.75, rim: "rgba(147,197,253,0.32)", fgRing: "rgba(12,16,34,0.34)" },
    pitch_black_void:  { floorY: 0.76, rim: "rgba(186,230,253,0.38)", fgRing: "rgba(2,3,8,0.45)" },
  };

  function getSceneActorScale(theme, baseScale = 1.05, shotType = null) {
    let factor = INDOOR_THEMES.has(theme) ? 0.85 : 0.68;
    // Mirror of get_scene_actor_scale: wide / top-down shots never shrink
    // the actor below 0.85x.
    if (shotType === "wide" || shotType === "bird_eye_down") factor = Math.max(factor, 0.85);
    return clamp(Number(baseScale || 1.05) * factor, 0.25, 3.20);
  }

  // ── Hero/actor layout solver: JS mirror of Python ──────────────────
  // Mirror of resolve_hero_actor_adjustment + _search_actor_decision +
  // _apply_solver_hysteresis (modules/cartoon_engine.py, Stream A
  // until-clean), with the geometry it depends on ported alongside:
  // compute_crop_window, design_actor_anchor, _hero_placement /
  // solve_hero_placement (modules/svg_vector_engine.py, incl. the
  // 487px drawn-width floor) and _compute_face_anchor (via the
  // existing computeFaceAnchor, which mirrors it).
  //
  // Semantics carried over verbatim: pinned-contract order, the
  // 5-sample design grid vs the single-sample per-frame (ctx) path,
  // worst-sample selection, occlusion budgets (0.20 discrete /
  // 0.50 backdrop), the dual head guard (face-anchor circle AND the
  // hips-centred head, both fully inside the crop window), the
  // 95% hero-visibility bar (dive-zoom samples exempt), the 48-cap
  // stage-1 prune, the feasible/budget/effort tiers in that order,
  // the 0.45 actor floor, and the hysteresis hold/glide (0.25s
  // smoothstep; snap only for a coarse caller past a hard bar).
  //
  // Known non-mirror points (see the parity probe report): the
  // solver judges the PYTHON crop window (computeCropWindow below),
  // while the preview's own camera transform (shake/handheld/pan
  // offsets, tilt units, max-zoom caps) still uses its pre-existing
  // JS numbers — the solver window and the preview viewport can
  // differ on those motions. The hysteresis state is one
  // module-level slot (JS is single-threaded) instead of Python's
  // threading.local; the shot fingerprint guards it. Stage size is
  // the canvas size here (Python renders at 1188x2112); the px
  // tolerances (1px head margin, 4px target gaps) therefore weigh
  // slightly differently at preview sizes.
  const HERO_EXTENTS = {
    captain_face: [-376, -446, 376, 376],
    glowing_eyes: [-486, -296, 486, 366],
    torn_map: [-438, -503, 407, 505],
    ghost_ship: [-476, -435, 476, 286],
    treasure_chest: [-432, -270, 432, 432],
    skull_island: [-446, -462, 457, 315],
    island_wide: [-446, -462, 446, 315],
    spike_trap: [-495, -653, 495, 435],
    bone_hand_lock: [-388, -375, 305, 605],
    curse_tablet: [-372, -452, 372, 452],
    sand_dust: [-485, -410, 485, 375],
    fire_sword: [-442, -346, 408, 448],
    monster_silhouettes: [-465, -414, 462, 362],
    fire_dragon: [-445, -435, 445, 416],
    time_crystal: [-372, -436, 372, 360],
    whale: [-432, -350, 485, 372],
    lava_golem: [-372, -385, 372, 384],
    airship: [-436, -316, 485, 387],
    clockwork_robot: [-312, -401, 312, 368],
    pearl: [-392, -362, 392, 358],
    dino_egg: [-342, -316, 342, 356],
    dino_nest: [-412, -300, 412, 356],
    sunken_dome: [-412, -387, 412, 354],
    floating_island: [-454, -415, 454, 386],
    wind_jewel: [-342, -436, 342, 358],
    fire_crystal: [-342, -436, 342, 358],
    clockwork_jewel: [-342, -436, 342, 358],
    scene_wide: [-356, -385, 357, 256],
  };
  const HERO_NOMINAL_W = {
    captain_face: 720, glowing_eyes: 880, torn_map: 720, ghost_ship: 780,
    treasure_chest: 660, skull_island: 720, island_wide: 720, spike_trap: 900,
    bone_hand_lock: 700, curse_tablet: 580, sand_dust: 760, fire_sword: 780,
    monster_silhouettes: 880, fire_dragon: 900, time_crystal: 680, whale: 900,
    lava_golem: 760, airship: 900, clockwork_robot: 640, pearl: 640,
    dino_egg: 620, dino_nest: 780, sunken_dome: 860, floating_island: 800,
    wind_jewel: 620, fire_crystal: 620, clockwork_jewel: 620, scene_wide: 680,
  };
  const HERO_DISCRETE_OBJECTS = new Set([
    "dino_nest", "dino_egg", "pearl", "wind_jewel", "fire_crystal",
    "clockwork_jewel", "time_crystal", "treasure_chest", "curse_tablet",
    "torn_map", "spike_trap", "bone_hand_lock", "clockwork_robot",
  ]);
  const HERO_OWNS_FRAME = new Set(["captain_face", "glowing_eyes", "monster_silhouettes"]);
  // R3-C mirror: the shared hide predicate (Python
  // shot_contract.hero_owns_frame_hides_actor) is GATE ∧ ¬EVIDENCE.
  // EVIDENCE = non-empty action_description/visual_action (those
  // fields choreograph the stickman), or a narration actor verb from
  // the shared _ACTOR_VERB_CUES vocabulary, whole-word matched like
  // Python's _has_kw. Intent-only specs have no evidence, so every
  // pinned no-action case keeps its old result exactly.
  const ACTOR_VERB_CUES = ["walk", "walks", "walking", "run", "runs", "running",
    "stand", "stands", "standing", "point", "points", "pointing", "kneel",
    "kneels", "kneeling", "sit", "sits", "sitting", "fly", "flies",
    "flying", "fall", "falls", "falling", "đi bộ", "chạy", "đứng",
    "chỉ tay", "quỳ", "ngồi", "bay", "rơi"];
  const ACTOR_VERB_RE = new RegExp(
    "(?:^|\\W)(?:" + ACTOR_VERB_CUES.map((c) => c.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|") + ")(?:$|\\W)", "i");
  function hasActorActionEvidence(sp) {
    if (!sp || typeof sp !== "object") return false;
    if (String(sp.action_description || "").trim()) return true;
    if (String(sp.visual_action || "").trim()) return true;
    return ACTOR_VERB_RE.test(String(sp.narration || ""));
  }
  const ACTOR_BOX_STANDING = [-240, -350, 240, 215];
  const ACTOR_BOX_HORIZONTAL = [-300, -300, 300, 310];
  const ACTOR_CORE_BOX = [-160, -260, 170, 215];
  const ACTOR_HORIZONTAL_ANIMS = new Set([
    "lie_flat_floor", "faint_flat", "crawl_ground", "freefall",
    "fall_tumble", "backflip_spin", "trip_fall",
  ]);

  function bboxOverlapArea(a, b) {
    const ox = Math.min(a[2], b[2]) - Math.max(a[0], b[0]);
    const oy = Math.min(a[3], b[3]) - Math.max(a[1], b[1]);
    return Math.max(0, ox) * Math.max(0, oy);
  }
  function bboxIntersect(a, b) {
    return [Math.max(a[0], b[0]), Math.max(a[1], b[1]), Math.min(a[2], b[2]), Math.min(a[3], b[3])];
  }
  function round3(v) { return Math.round(v * 1000) / 1000; }
  function cmpKeys(a, b) {
    const n = Math.max(a.length, b.length);
    for (let i = 0; i < n; i++) {
      const d = (a[i] || 0) - (b[i] || 0);
      if (d !== 0) return d < 0 ? -1 : 1;
    }
    return a.length - b.length;
  }
  // Python float(x): null / "" / non-numeric -> fallback (Number() alone
  // would silently coerce null/"" to 0).
  function pyNum(v, fallback) {
    if (v == null) return fallback;
    if (typeof v === "string" && v.trim() === "") return fallback;
    const n = Number(v);
    return isFinite(n) ? n : fallback;
  }
  function pyNumStrict(v) {
    if (v == null) return NaN;
    if (typeof v === "string" && v.trim() === "") return NaN;
    return Number(v);
  }

  function actorBoxFromXY(axPx, ayPx, sPx, anim, core) {
    const o = core ? ACTOR_CORE_BOX
      : (ACTOR_HORIZONTAL_ANIMS.has(String(anim || "").toLowerCase()) ? ACTOR_BOX_HORIZONTAL : ACTOR_BOX_STANDING);
    return [axPx + o[0] * sPx, ayPx + o[1] * sPx, axPx + o[2] * sPx, ayPx + o[3] * sPx];
  }

  // Mirror of design_actor_anchor (cartoon_engine).
  function designActorAnchor(scene, sxRaw, syRaw) {
    const sc = scene || {};
    const theme = String(sc.world_theme || "city_street").toLowerCase();
    const shot = String(sc.shot_type || "medium");
    const anim = String(sc.stickman_anim || "");
    const raw0 = sc.stickman_scale;
    let raw = 1.05;
    if (raw0 != null && raw0 !== "" && Number(raw0) !== 0 && isFinite(Number(raw0))) raw = Number(raw0);
    let s = getSceneActorScale(theme, raw, shot);
    let sx = Number(sxRaw), sy = Number(syRaw);
    const fgLock = sc.fg_container != null && sc.fg_container !== "none" && sc.fg_container !== "auto";
    const mode = sc.scale_mode;
    if (shot === "extreme_closeup") {
      s *= 1.15;
    } else if (shot === "closeup") {
      s *= 1.08;
    } else if (shot === "medium" && mode !== "giant" && mode !== "tiny") {
      s *= 1.16;
    } else if (shot === "wide" && mode !== "giant" && mode !== "tiny") {
      s = Math.max(s * 0.68, 0.58);
      if (!fgLock && anim !== "freefall" && anim !== "fly_sky") sy = Math.max(sy, 0.75);
    } else if (shot === "over_the_shoulder" && !fgLock) {
      if (anim === "slump_desk") { sx = 0.48; sy = 0.72; s *= 1.45; }
      else { sx = 0.28; sy = 0.84; s = Math.max(s * 1.95, 1.75); }
    } else if (shot === "silhouette_backlit") {
      s *= 1.32;
    } else if ((shot === "worm_eye_up" || shot === "low_angle") && mode !== "tiny") {
      s *= (shot === "worm_eye_up" ? 1.72 : 1.38);
      if (!fgLock && anim !== "freefall" && anim !== "fly_sky") sy = Math.max(sy, shot === "worm_eye_up" ? 0.82 : 0.77);
    } else if ((shot === "bird_eye_down" || shot === "high_angle") && mode !== "giant") {
      s *= (shot === "bird_eye_down" ? 0.72 : 0.80);
      if (!fgLock && !["freefall", "fall_tumble", "fly_sky", "float_panic"].includes(anim)) sy = Math.max(0.60, Math.min(0.72, sy));
    } else if (shot === "rule_thirds_left" && !fgLock) {
      sx = Math.min(sx, 0.34); s *= 1.18;
    } else if (shot === "rule_thirds_right" && !fgLock) {
      sx = Math.max(sx, 0.66); s *= 1.18;
    }
    return [sx, sy, s];
  }

  // Mirror of compute_crop_window (cartoon_engine): the SINGLE crop
  // implementation. Returns [x1, y1, cw, ch, zoom, tiltDeg, isSnap,
  // glitchTr, flashAlpha, irisFrac] in stage pixels. NOTE: the
  // shake/handheld/pan numbers here are Python's (band-limited shake
  // sines, 18/9 + 14/6 handheld, 190*sW pan); the preview's own
  // camera transform keeps its pre-existing JS numbers.
  function computeCropWindow(W, H, shotType, cameraMotion, t, dur, actorXY, faceXY, sScale, actorVisible, transitionIn, transitionOut) {
    const prog = clamp(t / Math.max(dur, 0.25), 0, 1);
    const sW = W / 1080.0;
    const ax = actorXY[0] * W, ay = actorXY[1] * H;
    const hx = faceXY[0], hy = faceXY[1];
    let tiltDeg = 0;
    let baseZoom, focusX, focusY;
    if (shotType === "extreme_closeup") { baseZoom = 3.55; focusX = hx; focusY = hy - 2 * sW; }
    else if (shotType === "closeup") { baseZoom = 2.35; focusX = hx; focusY = hy + 18 * sW; }
    else if (shotType === "wide") { baseZoom = 1.00; focusX = W * 0.5; focusY = H * 0.50; }
    else if (shotType === "over_the_shoulder") { baseZoom = 1.10; focusX = W * 0.52; focusY = H * 0.50; }
    else if (shotType === "silhouette_backlit") { baseZoom = 1.18; focusX = ax; focusY = hy + 70 * sW; }
    else if (shotType === "low_angle") { baseZoom = 1.22; focusX = ax; focusY = hy + 135 * sW; tiltDeg = 4.5; }
    else if (shotType === "worm_eye_up") { baseZoom = 1.34; focusX = ax; focusY = hy + 180 * sW; tiltDeg = 4.5; }
    else if (shotType === "high_angle") { baseZoom = 1.08; focusX = W * 0.5; focusY = hy + 10 * sW; tiltDeg = -3.5; }
    else if (shotType === "bird_eye_down") { baseZoom = 1.24; focusX = ax; focusY = hy - 35 * sW; tiltDeg = -4.5; }
    else if (shotType === "rule_thirds_left") { baseZoom = 1.24; focusX = Math.min(W * 0.78, ax + W * 0.14); focusY = hy + 72 * sW; }
    else if (shotType === "rule_thirds_right") { baseZoom = 1.24; focusX = Math.max(W * 0.22, ax - W * 0.14); focusY = hy + 72 * sW; }
    else if (shotType === "tracking") { baseZoom = 1.24; focusX = ax; focusY = hy + 85 * sW; }
    else if (shotType === "dutch_zoom") { baseZoom = 1.44; focusX = hx; focusY = hy + 36 * sW; tiltDeg = -10.5; }
    else { baseZoom = 1.18; focusX = ax; focusY = hy + 95 * sW; }

    let motionMult = 1.0;
    let isSnapMoment = false;
    if (cameraMotion === "zoom_in") {
      motionMult = 1.0 + 0.28 * easeOutCubic(prog);
    } else if (cameraMotion === "zoom_in_fast") {
      motionMult = 1.0 + 0.40 * easeOutBack(clamp(t / 0.36, 0, 1));
    } else if (cameraMotion === "zoom_out") {
      motionMult = 1.34 - 0.34 * easeOutCubic(prog);
    } else if (cameraMotion === "zoom_out_fast") {
      motionMult = 1.46 - 0.46 * easeOutCubic(clamp(t / 0.38, 0, 1));
    } else if (cameraMotion === "zoom_pulse") {
      motionMult = 1.06 + 0.16 * Math.abs(Math.sin(t * 3.4));
    } else if (cameraMotion === "shake") {
      const decay = Math.exp(-t * 2.2);
      motionMult = 1.14 + 0.10 * decay;
      focusX += (34.0 * (0.62 * Math.sin(t * 7.3) + 0.38 * Math.sin(t * 11.7 + 1.3))) * decay * sW;
      focusY += (26.0 * (0.62 * Math.cos(t * 8.1 + 0.6) + 0.38 * Math.cos(t * 12.3))) * decay * sW;
    } else if (cameraMotion === "pan_left") {
      motionMult = 1.12;
      focusX += (0.5 - easeOutCubic(prog)) * 190 * sW;
    } else if (cameraMotion === "pan_right") {
      motionMult = 1.12;
      focusX += (easeOutCubic(prog) - 0.5) * 190 * sW;
    } else if (cameraMotion === "face_snap_zoom") {
      if (prog < 0.36) {
        motionMult = 1.0 + 0.04 * (prog / 0.36);
      } else if (prog < 0.45) {
        const sp = easeOutBack((prog - 0.36) / 0.09);
        motionMult = 1.04 + 0.58 * sp;
        focusX = focusX * (1.0 - sp) + hx * sp;
        focusY = focusY * (1.0 - sp) + (hy + 12 * sW) * sp;
        tiltDeg += -2.8 * sp;
        isSnapMoment = true;
      } else {
        motionMult = 1.62 + 0.08 * ((prog - 0.45) / 0.55);
        focusX = hx; focusY = hy + 12 * sW;
        tiltDeg += -2.8;
      }
    } else if (cameraMotion === "double_punch") {
      if (prog < 0.35) {
        motionMult = 1.0 + 0.06 * (prog / 0.35);
      } else if (prog < 0.70) {
        const sp = easeOutBack(clamp((prog - 0.35) / 0.08, 0, 1));
        motionMult = 1.06 + 0.22 * sp;
        focusX = focusX * (1.0 - 0.5 * sp) + hx * (0.5 * sp);
        focusY = focusY * (1.0 - 0.5 * sp) + (hy + 30 * sW) * (0.5 * sp);
        isSnapMoment = (prog - 0.35) < 0.08;
      } else {
        const sp = easeOutBack(clamp((prog - 0.70) / 0.08, 0, 1));
        motionMult = 1.28 + 0.26 * sp;
        focusX = hx; focusY = hy + 20 * sW;
        isSnapMoment = (prog - 0.70) < 0.08;
      }
    } else if (cameraMotion === "freeze_punch") {
      if (prog >= 0.35 && prog <= 0.55) {
        const sp = easeOutBack(clamp((prog - 0.35) / 0.06, 0, 1));
        motionMult = 1.0 + 0.52 * sp;
        focusX = hx; focusY = hy + 15 * sW;
        isSnapMoment = true;
      } else if (prog > 0.55) {
        const sp = 1.0 - easeOutCubic(clamp((prog - 0.55) / 0.10, 0, 1));
        motionMult = 1.0 + 0.52 * sp;
      }
    } else if (cameraMotion === "handheld_cinematic") {
      motionMult = 1.06 + 0.14 * easeOutCubic(prog);
      focusX += (18 * Math.sin(t * 1.9) + 9 * Math.sin(t * 4.3)) * sW;
      focusY += (14 * Math.cos(t * 2.3) + 6 * Math.sin(t * 5.1)) * sW;
    }

    const DIVE_IN = ["dive_head", "dive_chest", "dive_stomach", "dive_skin_micro", "zoom_out_reveal"];
    const DIVE_OUT = ["dive_head", "dive_chest", "dive_stomach", "dive_skin_micro"];
    const trWin = (DIVE_IN.includes(transitionIn) || transitionIn === "pull_out_body") ? 0.34 : 0.18;
    const trOutWin = (DIVE_OUT.includes(transitionOut) || transitionOut === "pull_out_body") ? 0.36 : 0.18;
    let trPanDx = 0;
    let irisFrac = null;
    let flashAlpha = 0;
    let glitchTr = false;
    let diveZoomCap = 1.0;

    if (t < trWin && !["cut_clean", "auto", ""].includes(transitionIn)) {
      const pIn = 1.0 - easeOutCubic(t / trWin);
      if (DIVE_IN.includes(transitionIn)) {
        motionMult *= (1.0 + 0.92 * Math.pow(pIn, 1.4));
        flashAlpha = 0.28 * pIn;
        diveZoomCap = Math.max(diveZoomCap, 3.2);
      } else if (transitionIn === "pull_out_body") {
        motionMult *= (1.0 + 1.85 * Math.pow(pIn, 1.5));
        diveZoomCap = Math.max(diveZoomCap, 4.2);
      } else if (transitionIn === "zoom_through") {
        motionMult *= (1.0 + 0.55 * pIn);
      } else if (transitionIn === "whip_pan_left") {
        trPanDx = 420 * pIn * sW;
      } else if (transitionIn === "whip_pan_right") {
        trPanDx = -420 * pIn * sW;
      } else if (transitionIn === "flash_cut") {
        flashAlpha = 0.85 * pIn;
      } else if (transitionIn === "glitch_cut") {
        glitchTr = true;
      } else if (transitionIn === "iris_wipe") {
        irisFrac = 1.0 - pIn;
      }
    }
    const rem = dur - t;
    if (rem < trOutWin && !["cut_clean", "auto", ""].includes(transitionOut)) {
      const pOut = easeInOutQuint(1.0 - Math.max(0.0, rem) / trOutWin);
      if (DIVE_OUT.includes(transitionOut)) {
        const anc = resolveDiveAnchor(transitionOut, W, H, ax, ay, hx, hy, sScale);
        focusX = focusX * (1.0 - pOut) + anc.x * pOut;
        focusY = focusY * (1.0 - pOut) + anc.y * pOut;
        motionMult *= (1.0 + 4.2 * Math.pow(pOut, 1.65));
        diveZoomCap = transitionOut === "dive_skin_micro" ? 6.2 : 5.6;
        isSnapMoment = isSnapMoment || (pOut > 0.32);
        if (pOut > 0.78) flashAlpha = Math.max(flashAlpha, 0.22 * ((pOut - 0.78) / 0.22));
      } else if (transitionOut === "pull_out_body") {
        irisFrac = Math.max(0.05, 1.0 - 0.88 * pOut);
        motionMult *= Math.max(0.65, 1.0 - 0.28 * pOut);
      } else if (transitionOut === "zoom_through") {
        motionMult *= (1.0 + 0.65 * pOut);
      } else if (transitionOut === "whip_pan_left") {
        trPanDx -= 420 * pOut * sW;
      } else if (transitionOut === "whip_pan_right") {
        trPanDx += 420 * pOut * sW;
      } else if (transitionOut === "flash_cut") {
        flashAlpha = Math.max(flashAlpha, 0.78 * pOut);
      } else if (transitionOut === "glitch_cut") {
        glitchTr = true;
      } else if (transitionOut === "iris_wipe") {
        irisFrac = Math.max(0.02, 1.0 - pOut);
      }
    }
    focusX += trPanDx;
    let maxZoom;
    if (!actorVisible) {
      baseZoom = Math.min(baseZoom, 1.16);
      focusX = focusX * 0.2 + (W * 0.50) * 0.8;
      focusY = focusY * 0.2 + (H * 0.48) * 0.8;
      maxZoom = Math.max(1.24, diveZoomCap);
    } else if (diveZoomCap > 3.5) {
      maxZoom = diveZoomCap;
    } else if (shotType === "extreme_closeup") {
      maxZoom = Math.max(4.20, diveZoomCap);
    } else if (shotType === "closeup") {
      maxZoom = Math.max(2.85, diveZoomCap);
    } else if (["face_snap_zoom", "freeze_punch", "double_punch"].includes(cameraMotion)) {
      maxZoom = Math.max(2.25, diveZoomCap);
    } else {
      maxZoom = Math.max(1.95, diveZoomCap);
    }
    let zoom = Math.max(1.0, Math.min(maxZoom, baseZoom * motionMult));
    if (Math.abs(tiltDeg) > 0.1) zoom = Math.max(zoom, 1.32);

    const cw = Math.min(W, W / zoom);
    const ch = Math.min(H, H / zoom);
    let x1 = clamp(focusX - cw / 2.0, 0, W - cw);
    let y1 = clamp(focusY - ch / 2.0, 0, H - ch);
    if (actorVisible) {
      const headR = 59.0 * (W / 1080.0) * Math.max(sScale, 0) * 1.15 + 0.02 * W;
      const headAxisClamp = (c1, csize, f, total) => {
        const lo = Math.max(0.0, f + headR - csize);
        const hi = Math.min(total - csize, f - headR);
        if (lo <= hi) return clamp(c1, lo, hi);
        return Math.max(0.0, Math.min(total - csize, f - csize / 2.0));
      };
      x1 = headAxisClamp(x1, cw, hx, W);
      y1 = headAxisClamp(y1, ch, hy, H);
    }
    return [x1, y1, cw, ch, zoom, tiltDeg, isSnapMoment, glitchTr, flashAlpha, irisFrac];
  }

  function heroBBox(heroProp, cx, cy, s) {
    const e = HERO_EXTENTS[String(heroProp)] || HERO_EXTENTS.scene_wide;
    const sc = Math.max(Number(s), 0.05);
    return [cx + e[0] * sc, cy + e[1] * sc, cx + e[2] * sc, cy + e[3] * sc];
  }

  // Mirror of design_crop_window (svg_vector_engine): design-x window
  // visible at the framing's design zoom, sampled from
  // computeCropWindow at 1080x1920 over a prog grid.
  function designCropWindow(scene, anchorX, heroCx) {
    const sc = scene || {};
    const shot = String(sc.shot_type || "medium");
    const motion = String(sc.camera_motion || "zoom_in");
    const trIn = sc.transition_in ? String(sc.transition_in) : "";
    const trOut = sc.transition_out ? String(sc.transition_out) : "";
    let sx0 = pyNumStrict(sc.stickman_x), sy0 = pyNumStrict(sc.stickman_y);
    let sx1 = sc.stickman_end_x == null ? sx0 : pyNumStrict(sc.stickman_end_x);
    let sy1 = sc.stickman_end_y == null ? sy0 : pyNumStrict(sc.stickman_end_y);
    if (!isFinite(sx0) || !isFinite(sy0) || !isFinite(sx1) || !isFinite(sy1)) {
      sx0 = 0.5; sy0 = 0.67; sx1 = 0.5; sy1 = 0.67;
    }
    const wins = [];
    let zoomMax = 1.0;
    for (const prog of [0.0, 0.25, 0.5, 0.75, 1.0]) {
      const p = easeOutCubic(prog);
      const [ax, ay, ss] = designActorAnchor(sc, sx0 + (sx1 - sx0) * p, sy0 + (sy1 - sy0) * p);
      const face = [ax * 1080.0, ay * 1920.0 - 187.0 * ss];
      const w = computeCropWindow(1080, 1920, shot, motion, prog * 1.5, 1.5, [ax, ay], face, ss, true, trIn, trOut);
      wins.push(w);
      zoomMax = Math.max(zoomMax, w[4]);
    }
    const cw = 1080.0 / zoomMax;
    const mid = wins[2];
    const centre = mid[0] + mid[2] / 2.0;
    let x1 = Math.max(0.0, Math.min(1080.0 - cw, centre - cw / 2.0));
    const [axMid, ayMid, ssMid] = designActorAnchor(sc, (sx0 + sx1) / 2.0, (sy0 + sy1) / 2.0);
    void ayMid;
    const headR = 59.0 * ssMid * 1.15 + 0.02 * 1080.0;
    const fx = axMid * 1080.0;
    const lo = Math.max(0.0, fx + headR - cw);
    const hi = Math.min(1080.0 - cw, fx - headR);
    if (lo <= hi) x1 = clamp(x1, lo, hi);
    return [x1, x1 + cw];
  }

  // Mirror of solve_hero_placement (svg_vector_engine), including the
  // 487px drawn-width floor (486px QA pin + 1px guard) and the OTS
  // 0.35x floor. Only the returned (cx, cy, s) is used here, as the
  // hero bbox input to the actor-side solver.
  function solveHeroPlacement(heroProp, heroCx, heroCy, heroS, framing, shotType, scene) {
    const fr = String(framing || "medium").toLowerCase();
    if (["closeup", "macro", "top_down", "low_angle"].includes(fr)) return [heroCx, heroCy, heroS];
    if (!HERO_DISCRETE_OBJECTS.has(heroProp)) return [heroCx, heroCy, heroS];
    const [winLeft, winRight] = designCropWindow(scene, 540.0, heroCx);
    const winW = winRight - winLeft;
    let scale = 1.0;
    const nominalW = Number(HERO_NOMINAL_W[heroProp] || 620);
    const floor = Math.max(0.4, 487.0 / Math.max(1.0, nominalW * Math.max(heroS, 0.1)));
    const floorEff = fr === "ots" ? 0.35 : floor;
    const extents = (scMult) => {
      const hb = heroBBox(heroProp, heroCx, heroCy, heroS * scMult);
      return [hb[0] - heroCx, hb[2] - heroCx, hb[2] - hb[0]];
    };
    let [dx0, dx1, heroW] = extents(scale);
    if (heroW > winW - 40.0 && heroW > 0) {
      const need = (winW - 40.0) / heroW;
      scale = winW - 40.0 >= 487.0 ? Math.max(floor, need) : Math.max(0.4, need);
      [dx0, dx1, heroW] = extents(scale);
    }
    let lo = winLeft - dx0 + 8.0;
    let hi = winRight - dx1 - 8.0;
    let cx;
    if (lo > hi) cx = (winLeft + winRight) / 2.0;
    else cx = Math.min(Math.max(heroCx, lo), hi);
    try {
      const sc = scene || {};
      let sx0 = pyNumStrict(sc.stickman_x), sy0 = pyNumStrict(sc.stickman_y);
      if (!isFinite(sx0) || !isFinite(sy0)) { sx0 = 0.5; sy0 = 0.67; }
      const [ax, ay, ss] = designActorAnchor(sc, sx0, sy0);
      const ab = actorBoxFromXY(ax * 1080.0, ay * 1920.0, ss, String(sc.stickman_anim || ""), true);
      let hb2 = heroBBox(heroProp, cx, heroCy, heroS * scale);
      let ox = Math.min(hb2[2], ab[2]) - Math.max(hb2[0], ab[0]);
      let oy = Math.min(hb2[3], ab[3]) - Math.max(hb2[1], ab[1]);
      if (ox > 0 && oy > 0) {
        const actorW = ab[2] - ab[0];
        const target = winW - actorW - 24.0;
        if (target > 0 && heroW > target && scale * (target / heroW) >= floorEff) {
          scale *= target / heroW;
          [dx0, dx1, heroW] = extents(scale);
          lo = winLeft - dx0 + 8.0;
          hi = winRight - dx1 - 8.0;
          if (lo > hi) cx = (winLeft + winRight) / 2.0;
          else cx = Math.min(Math.max(cx, lo), hi);
          hb2 = heroBBox(heroProp, cx, heroCy, heroS * scale);
          ox = Math.min(hb2[2], ab[2]) - Math.max(hb2[0], ab[0]);
          oy = Math.min(hb2[3], ab[3]) - Math.max(hb2[1], ab[1]);
        }
        if (ox > 0 && oy > 0) {
          const gap = 12.0;
          const goLeft = ax * 1080.0 >= (winLeft + winRight) / 2.0;
          const sides = goLeft ? ["left", "right"] : ["right", "left"];
          let placed = false;
          for (const side of sides) {
            const avail = side === "left" ? (ab[0] - gap) - (winLeft + 8.0) : (winRight - 8.0) - (ab[2] + gap);
            if (avail <= 0) continue;
            let scTry = scale, dx0Try = dx0, dx1Try = dx1, wTry = heroW;
            if (wTry > avail) {
              const need = avail / wTry;
              if (scTry * need >= floorEff) {
                scTry *= need;
                const e2 = extents(scTry);
                dx0Try = e2[0]; dx1Try = e2[1]; wTry = e2[2];
              }
            }
            if (wTry > avail + 1.0) continue;
            const cand = side === "left" ? ab[0] - gap - dx1Try : ab[2] + gap - dx0Try;
            const lo2 = winLeft - dx0Try + 8.0;
            const hi2 = winRight - dx1Try - 8.0;
            if (lo2 - 1.0 <= cand && cand <= hi2 + 1.0) {
              scale = scTry; dx0 = dx0Try; dx1 = dx1Try; heroW = wTry;
              cx = Math.min(Math.max(cand, lo2), hi2);
              placed = true;
              break;
            }
          }
          if (!placed && (fr === "ots" || fr === "over_the_shoulder")) {
            const openRight = ax * 1080.0 < (winLeft + winRight) / 2.0;
            const third = openRight ? winLeft + (2.0 / 3.0) * winW : winLeft + (1.0 / 3.0) * winW;
            let scFit = scale, dx0f = dx0, dx1f = dx1, wf = heroW;
            if (wf > winW - 16.0 && wf > 0) {
              const need = (winW - 16.0) / wf;
              if (scFit * need >= floorEff) {
                scFit *= need;
                const e3 = extents(scFit);
                dx0f = e3[0]; dx1f = e3[1]; wf = e3[2];
              }
            }
            const loF = winLeft - dx0f + 8.0;
            const hiF = winRight - dx1f - 8.0;
            if (loF <= hiF) {
              scale = scFit; dx0 = dx0f; dx1 = dx1f; heroW = wf;
              cx = Math.min(Math.max(third, loF), hiF);
              placed = true;
            }
          }
          if (!placed) {
            cx = lo <= hi ? Math.min(Math.max(cx, lo), hi) : cx;
          }
        }
      }
    } catch (e) { /* Python: except Exception: pass */ }
    return [cx, heroCy, heroS * scale];
  }

  function heroPlacement(scene, framing, shotType, heroProp) {
    const st = String(shotType || "medium").toLowerCase();
    const fr = String(framing || "medium").toLowerCase();
    let cx = st === "rule_thirds_right" ? 810.0 : (st === "rule_thirds_left" ? 270.0 : 540.0);
    let cy, s;
    if (fr === "closeup") { cx = 540.0; cy = 880.0; s = 1.0; }
    else if (fr === "macro") { cy = 960.0; s = 1.0; }
    else if (fr === "top_down") { cx = 540.0; cy = 960.0; s = 1.0; }
    else if (fr === "low_angle") { cx = 540.0; cy = 1080.0; s = 1.05; }
    else { cy = 1125.0; s = 1.0; }
    if (!heroProp) return [cx, cy, s];
    return solveHeroPlacement(heroProp, cx, cy, s, fr, st, scene);
  }

  // Per-frame hysteresis state (Python: threading.local). One slot,
  // guarded by the shot fingerprint; a fingerprint change, a time
  // rewind, or a missing state resets to the fresh decision.
  let _solverHystState = null;
  const HYST_BLEND_DUR = 0.25;
  function resetSolverHysteresis() { _solverHystState = null; }

  // Mirror of _search_actor_decision (cartoon_engine).
  function searchActorDecision(evalSample, primary, samples, heroBox, W, H, budget, isOts, enforceSliver) {
    const [tP, [axP, ayP], ssP] = primary;
    void tP; void ayP;
    const heroWFull = Math.max(1.0, heroBox[2] - heroBox[0]);
    const fullW = (W / 1080.0) * ssP * (ACTOR_CORE_BOX[2] - ACTOR_CORE_BOX[0]);
    const primMt = evalSample(primary, 1.0, axP);
    const winBox = primMt.winBox;
    const hbVis = primMt.hbVis;

    const targets = new Map();
    const winW = Math.max(1.0, winBox[2] - winBox[0]);
    for (const m of [1.0, 0.85, 0.70, 0.55, 0.45]) {
      const half = fullW * m / 2.0;
      const cands = [
        axP,
        (hbVis[0] - half - 4.0) / W,
        (hbVis[2] + half + 4.0) / W,
        (winBox[0] + half + 4.0) / W,
        (winBox[2] - half - 4.0) / W,
        (winBox[0] + 0.18 * winW) / W,
        (winBox[0] + 0.82 * winW) / W,
        0.08, 0.16, 0.24, 0.76, 0.84, 0.92,
      ];
      for (const c of cands) {
        const cc = clamp(Number(c), 0.0, 1.0);
        targets.set(m + "|" + round3(cc), [m, round3(cc)]);
      }
    }
    void tP; void heroWFull;

    const allMetrics = (m, eAx) => samples.map((s) => evalSample(s, m, eAx));
    const worst = (mts) => ({
      wocc: Math.max(...mts.map((mt) => mt.occ)),
      mvis: Math.min(...mts.map((mt) => mt.vis)),
      mavis: Math.min(...mts.map((mt) => mt.avis)),
      headAll: mts.every((mt) => mt.headOk),
      waov: Math.max(...mts.map((mt) => mt.aov)),
    });
    const feasible = (mts) => {
      const w = worst(mts);
      if (!w.headAll || w.mavis < 0.30 || w.wocc > budget) return false;
      for (const mt of mts) if (mt.zoom <= 2.2 && mt.vis < 0.95) return false;
      if (enforceSliver && w.waov > 1.0) return false;
      return true;
    };
    const baseMts = allMetrics(1.0, axP);
    const baseW = worst(baseMts);

    const stage1 = [];
    for (const [m, eAx] of [...targets.values()].sort((a, b) => (a[0] - b[0]) || (a[1] - b[1]))) {
      const mt = evalSample(primary, m, eAx);
      if (!mt.headOk || mt.avis < 0.30 || mt.vis < 0.85) continue;
      stage1.push({ key: [Math.max(0.0, mt.occ - budget), -m, Math.abs(eAx - axP), mt.occ], m, eAx });
    }
    stage1.sort((a, b) => cmpKeys(a.key, b.key));
    let candidates;
    if (samples.length > 1) {
      const kept = new Map();
      kept.set("1|" + round3(axP), [1.0, round3(axP)]);
      for (const r of stage1.slice(0, 48)) kept.set(r.m + "|" + r.eAx, [r.m, r.eAx]);
      candidates = [...kept.values()].sort((a, b) => (a[0] - b[0]) || (a[1] - b[1]));
    } else {
      candidates = [...targets.values()].sort((a, b) => (a[0] - b[0]) || (a[1] - b[1]));
    }

    let bestFeasible = null, bestBudget = null, bestEffort = null;
    for (const [m, eAx] of candidates) {
      const mts = allMetrics(m, eAx);
      const w = worst(mts);
      const shift = Math.abs(eAx - axP);
      const vshort = Math.max(0.0, ...mts.filter((mt) => mt.zoom <= 2.2).map((mt) => Math.max(0.0, 0.95 - mt.vis)));
      if (feasible(mts)) {
        const key = [Math.max(0.0, w.wocc - budget), -m, shift, w.wocc];
        if (!bestFeasible || cmpKeys(key, bestFeasible.key) < 0) bestFeasible = { key, m, eAx, mvis: w.mvis, wocc: w.wocc, waov: w.waov };
      }
      if (w.headAll && w.mvis >= 0.85 && w.mavis >= 0.30) {
        const key = [Math.max(0.0, w.wocc - budget), vshort, -m, shift, w.wocc];
        if (!bestBudget || cmpKeys(key, bestBudget.key) < 0) bestBudget = { key, m, eAx, mvis: w.mvis, wocc: w.wocc, waov: w.waov };
      }
      let ekey = enforceSliver
        ? [Math.max(0.0, w.wocc - budget), -w.mvis, w.wocc, w.waov, -m, shift]
        : [-w.mvis, w.wocc, -m, shift];
      ekey = [(w.headAll ? 0 : 1)].concat(ekey);
      if (!bestEffort || cmpKeys(ekey, bestEffort.key) < 0) bestEffort = { key: ekey, m, eAx, mvis: w.mvis, wocc: w.wocc, waov: w.waov };
    }
    const chosen = bestFeasible || bestBudget || bestEffort;
    if (!chosen) return [1.0, null];
    if (chosen.m === 1.0 && Math.abs(chosen.eAx - axP) < 0.005) return [1.0, null];
    if (chosen.wocc < baseW.wocc - 0.02 || chosen.mvis > baseW.mvis + 0.02 ||
        (enforceSliver && chosen.waov < baseW.waov - 0.02)) {
      return [chosen.m, chosen.eAx];
    }
    return [1.0, null];
  }

  function solverFingerprint(scene, dur, W, H) {
    let intent = scene && scene.shot_intent;
    if (typeof intent === "string") {
      try { intent = JSON.parse(intent); } catch (e) { intent = null; }
    }
    if (typeof intent !== "object" || !intent) intent = {};
    const fv = (v) => (v == null ? "None" : String(v));
    return [
      String(scene.shot_type || ""), String(scene.camera_motion || ""),
      String(scene.transition_in || ""), String(scene.transition_out || ""),
      String(intent.hero_prop || ""), String(intent.framing || ""),
      String(intent.subject || ""), String(scene.world_theme || ""),
      String(scene.stickman_anim || ""), fv(scene.stickman_x),
      fv(scene.stickman_y), fv(scene.stickman_end_x),
      fv(scene.stickman_end_y), fv(scene.stickman_scale),
      String(scene.scale_mode || ""), String(Number(dur)), String(W), String(H),
    ].join("\u0001");
  }

  // Mirror of _apply_solver_hysteresis (cartoon_engine).
  function applySolverHysteresis(scene, dur, W, H, t, ax, freshMult, freshEdge, currentSample, evalSample, budget, enforceSliver) {
    const fp = solverFingerprint(scene, dur, W, H);
    const freshEdgeNum = freshEdge != null ? Number(freshEdge) : Number(ax);
    let st = _solverHystState;
    if (!st || st.fp !== fp || Number(t) < Number(st.lastT) - 1e-6) {
      st = { fp, lastT: Number(t), heldMult: Number(freshMult), heldEdge: freshEdgeNum, blend: null };
      _solverHystState = st;
      return [Number(freshMult), freshEdge != null ? freshEdge : null];
    }
    const norm = (m, e) => {
      if (Math.abs(Number(m) - 1.0) < 0.005 && Math.abs(Number(e) - Number(ax)) < 0.005) return [1.0, null];
      return [Number(m), round3(Number(e))];
    };
    const cost = (mt) => {
      let c = 0.0;
      if (!mt.headOk) c += 5.0;
      if (mt.zoom <= 2.2) c += 10.0 * Math.max(0.0, 0.95 - mt.vis);
      c += 3.0 * Math.max(0.0, mt.occ - budget);
      c += 0.3 * mt.occ;
      c += 2.0 * Math.max(0.0, 0.30 - mt.avis);
      if (enforceSliver) c += Math.min(0.5, 0.05 * Math.max(0.0, mt.aov - 1.0));
      return c;
    };
    const hardTerms = (mt) => [
      mt.headOk ? 0 : 1,
      mt.zoom <= 2.2 ? Math.max(0.0, 0.95 - mt.vis) : 0.0,
      Math.max(0.0, mt.occ - budget),
      Math.max(0.0, 0.30 - mt.avis),
    ];
    const prevT = Number(st.lastT);
    st.lastT = Number(t);
    const heldM = Number(st.heldMult), heldE = Number(st.heldEdge);
    let mtHeld, mtFresh;
    try {
      mtHeld = evalSample(currentSample, heldM, heldE);
      mtFresh = evalSample(currentSample, Number(freshMult), freshEdgeNum);
    } catch (e) {
      return norm(heldM, heldE);
    }
    const hh = hardTerms(mtHeld), hf = hardTerms(mtFresh);
    const shouldSwitch = (cost(mtFresh) < cost(mtHeld) - 0.05
      || hf[0] < hh[0]
      || (hf[1] === 0.0 && hh[1] > 0.0) || hf[1] < hh[1] - 0.005
      || (hf[2] === 0.0 && hh[2] > 0.0) || hf[2] < hh[2] - 0.01
      || (hf[3] === 0.0 && hh[3] > 0.0) || hf[3] < hh[3] - 0.02);
    const hard = (mt) => (!mt.headOk || mt.occ > budget || mt.avis < 0.30 || (mt.zoom <= 2.2 && mt.vis < 0.95));
    if (shouldSwitch && hard(mtHeld) && Number(t) - prevT > HYST_BLEND_DUR) {
      st.heldMult = Number(freshMult); st.heldEdge = freshEdgeNum;
      st.blend = null;
      st.blendCurrent = [Number(freshMult), freshEdgeNum];
      return norm(Number(freshMult), freshEdgeNum);
    }
    if (shouldSwitch && (Math.abs(Number(freshMult) - heldM) > 0.005 || Math.abs(freshEdgeNum - heldE) > 0.005)) {
      const from = st.blendCurrent || [heldM, heldE];
      st.blend = { from, to: [Number(freshMult), freshEdgeNum], t0: Number(t) };
      st.heldMult = Number(freshMult); st.heldEdge = freshEdgeNum;
    }
    if (st.blend) {
      const bl = st.blend;
      let u = (Number(t) - bl.t0) / HYST_BLEND_DUR;
      if (u >= 1.0) {
        st.blend = null;
        st.blendCurrent = bl.to;
        return norm(bl.to[0], bl.to[1]);
      }
      u = u * u * (3.0 - 2.0 * u);
      const m = bl.from[0] + (bl.to[0] - bl.from[0]) * u;
      const e = bl.from[1] + (bl.to[1] - bl.from[1]) * u;
      st.blendCurrent = [m, e];
      return norm(m, e);
    }
    st.blendCurrent = [heldM, heldE];
    return norm(heldM, heldE);
  }

  // Mirror of resolve_hero_actor_adjustment (cartoon_engine).
  // spec is the scene spec (shot_intent may be an object, or — JS-only
  // tolerance kept from the old heuristic — a JSON string).
  // ctx, when given, is the per-frame path: { t, dur, actorXY:[x,y],
  // faceXY:[x,y], sScale, stageSize:[W,H], anim, effT }. Without ctx
  // the design-time 5-sample grid is evaluated (pure; no hysteresis).
  // Returns { hide, mult, edgeX }.
  function resolveHeroActorAdjustment(spec, ctx) {
    let intent = spec && spec.shot_intent;
    if (typeof intent === "string") {
      try { intent = JSON.parse(intent); } catch (e) { intent = null; }
    }
    if (!spec || spec.force_actor_visible) return { hide: false, mult: 1, edgeX: null };
    if (typeof intent !== "object" || !intent) intent = {};
    const hero = String(intent.hero_prop || "");
    if (!hero) return { hide: false, mult: 1, edgeX: null };
    const framing = String(intent.framing || "medium").toLowerCase();
    const shotType = String(spec.shot_type || "medium");
    const cameraMotion = String(spec.camera_motion || "zoom_in");
    const trIn = String(spec.transition_in || "cut_clean");
    const trOut = String(spec.transition_out || "cut_clean");
    const anim = String(spec.stickman_anim || "");
    const subject = String(intent.subject || "");
    // Pinned contracts, in Python order: silhouette-entity shrink
    // precedes the general hide rule.
    if (framing === "silhouette" && (hero === "monster_silhouettes" || subject === "entity")) {
      const sx0 = pyNum(spec.stickman_x, 0.5);
      const edgeX = (sx0 >= 0.35 && sx0 <= 0.65) ? 0.86 : null;
      return { hide: false, mult: 0.45, edgeX };
    }
    if ((framing === "macro" || framing === "closeup" || framing === "silhouette" ||
        HERO_OWNS_FRAME.has(hero)) && !hasActorActionEvidence(spec)) {
      return { hide: true, mult: 1, edgeX: null };
    }
    // Degenerate input (intent-only dict): keep no-adjustment.
    if (!("shot_type" in spec) && !("stickman_x" in spec) && !("camera_motion" in spec)) {
      return { hide: false, mult: 1, edgeX: null };
    }

    let W, H, dur, samples;
    if (ctx && Array.isArray(ctx.stageSize)) { W = Number(ctx.stageSize[0]); H = Number(ctx.stageSize[1]); }
    else { W = 1188; H = 2112; }
    const kx = W / 1080.0;
    const placed = heroPlacement(spec, framing, shotType, hero);
    const hb1080 = heroBBox(hero, placed[0], placed[1], placed[2]);
    const heroBox = [hb1080[0] * kx, hb1080[1] * (H / 1920.0), hb1080[2] * kx, hb1080[3] * (H / 1920.0)];

    if (ctx) {
      dur = Number(ctx.dur) || 1.5;
      const tVal = Number(ctx.t);
      const tt = isFinite(tVal) ? tVal : 0.75;
      samples = [[tt, [Number(ctx.actorXY[0]), Number(ctx.actorXY[1])], Number(ctx.sScale) || 1.0,
                  [Number(ctx.faceXY[0]), Number(ctx.faceXY[1])]]];
    } else {
      dur = 1.5;
      samples = [];
      // Python: float(get("stickman_end_x", sx0)) — an ABSENT end
      // point defaults to the start point (no exception); a PRESENT
      // but unparseable value raises and resets ALL four to defaults.
      let sx0 = pyNumStrict(spec.stickman_x), sy0 = pyNumStrict(spec.stickman_y);
      let sx1 = spec.stickman_end_x == null ? sx0 : pyNumStrict(spec.stickman_end_x);
      let sy1 = spec.stickman_end_y == null ? sy0 : pyNumStrict(spec.stickman_end_y);
      if (!isFinite(sx0) || !isFinite(sy0) || !isFinite(sx1) || !isFinite(sy1)) {
        sx0 = 0.5; sy0 = 0.67; sx1 = 0.5; sy1 = 0.67;
      }
      for (const prog of [0.0, 0.25, 0.5, 0.75, 1.0]) {
        const p = easeOutCubic(prog);
        const [ax, ay, ss] = designActorAnchor(spec, sx0 + (sx1 - sx0) * p, sy0 + (sy1 - sy0) * p);
        samples.push([prog * dur, [ax, ay], ss, [ax * W, ay * H - 187.0 * ss * kx]]);
      }
    }

    const faceFor = (ax, ay, ss, m, t, fb) => {
      if (ctx) {
        try {
          const effRaw = Number(ctx.effT);
          const effT = effRaw ? effRaw : t;
          const f = computeFaceAnchor(anim, effT, ax, ay, ss * m, W, H);
          return [f.hx, f.hy];
        } catch (e) { return fb; }
      }
      return [ax * W, ay * H - 187.0 * ss * m * kx];
    };
    const sampleState = (t, ax, ay, ss, face, m) => {
      const faceUsed = faceFor(ax, ay, ss, m, t, face);
      const win = computeCropWindow(W, H, shotType, cameraMotion, t, dur, [ax, ay], faceUsed, ss * m, true, trIn, trOut);
      const winBox = [win[0], win[1], win[0] + win[2], win[1] + win[3]];
      const ab = actorBoxFromXY(ax * W, ay * H, (W / 1080.0) * ss * m, anim, true);
      const hbVis = bboxIntersect(heroBox, winBox);
      const abVis = bboxIntersect(ab, winBox);
      const ov = bboxOverlapArea(hbVis, abVis);
      const fill = Math.max(0.0, hbVis[2] - hbVis[0]) / Math.max(win[2], 1.0);
      return { winBox, ab, hbVis, ov, fill, zoom: win[4], faceUsed };
    };

    let best = null;
    const sampleStates = [];
    for (const [t, [ax, ay], ss, face] of samples) {
      const st = sampleState(t, ax, ay, ss, face, 1.0);
      sampleStates.push([t, ax, ay, ss, face, st]);
      const key = [st.ov, st.fill];
      if (!best || cmpKeys(key, best.key) > 0) best = { key, t, ax, ay, ss, face, st };
    }
    const { t, ax, ay, ss, face } = best;
    const winBox = best.st.winBox, ab = best.st.ab, hbVis = best.st.hbVis, ov = best.st.ov;
    const actorArea = Math.max(1.0, (ab[2] - ab[0]) * (ab[3] - ab[1]));
    const heroWFull = Math.max(1.0, heroBox[2] - heroBox[0]);
    const heroVisW0 = Math.max(0.0, hbVis[2] - hbVis[0]);
    const vis0 = heroVisW0 / heroWFull;
    const heroVisArea0 = Math.max(1.0, heroVisW0 * Math.max(0.0, hbVis[3] - hbVis[1]));
    const occ0 = ov / heroVisArea0;
    const budget = HERO_DISCRETE_OBJECTS.has(hero) ? 0.20 : 0.50;
    const isOts = shotType === "over_the_shoulder";
    const aovOf = (stt) => {
      const ah = Math.max(1.0, (stt.hbVis[2] - stt.hbVis[0]) * Math.max(0.0, stt.hbVis[3] - stt.hbVis[1]));
      const aav = Math.max(1.0, bboxOverlapArea(stt.ab, stt.winBox));
      let allow = 0.05 * aav;
      if (isOts) allow = Math.max(allow, 0.35 * Math.min(ah, aav));
      return stt.ov / allow;
    };

    let needsSearch = ov > 0.05 * actorArea && (occ0 > budget || (HERO_DISCRETE_OBJECTS.has(hero) && vis0 < 0.85));
    if (!needsSearch && ctx) {
      for (const [, axx, ayy, sss, ff, stt] of sampleStates) {
        void ayy;
        const a2 = Math.max(1.0, (stt.ab[2] - stt.ab[0]) * (stt.ab[3] - stt.ab[1]));
        const hw2 = Math.max(0.0, stt.hbVis[2] - stt.hbVis[0]);
        const ha2 = Math.max(1.0, hw2 * Math.max(0.0, stt.hbVis[3] - stt.hbVis[1]));
        const vis2 = hw2 / heroWFull;
        if (stt.ov > 0.05 * a2 && stt.ov / ha2 <= budget && vis2 >= 0.85 && aovOf(stt) > 1.0) {
          needsSearch = true;
          break;
        }
        void axx; void sss; void ff;
      }
    }

    const evalSample = (sample, m, edgeAx) => {
      const [stT, [stAx, stAy], stSs, stFace] = sample;
      void stAx;
      const stt = sampleState(stT, edgeAx, stAy, stSs, stFace, m);
      const wb = stt.winBox, abx = stt.ab, hbv = stt.hbVis, ovx = stt.ov;
      const visx = Math.max(0.0, hbv[2] - hbv[0]) / heroWFull;
      const harea = Math.max(1.0, (hbv[2] - hbv[0]) * Math.max(0.0, hbv[3] - hbv[1]));
      const occx = ovx / harea;
      const aarea = Math.max(1.0, (abx[2] - abx[0]) * (abx[3] - abx[1]));
      const avisx = bboxOverlapArea(abx, wb) / aarea;
      const aareaVis = Math.max(1.0, bboxOverlapArea(abx, wb));
      let allowx = 0.05 * aareaVis;
      if (isOts) allowx = Math.max(allowx, 0.35 * Math.min(harea, aareaVis));
      const aovx = ovx / allowx;
      // Dual head model: face-anchor circle AND hips-centred box.
      const kx2 = W / 1080.0;
      const hrx = 59.0 * kx2 * stSs * m * 1.15 + 0.02 * W;
      const [fx2, fy2] = stt.faceUsed;
      const narrow = (wb[2] - wb[0] < 2.0 * hrx || wb[3] - wb[1] < 2.0 * hrx);
      let headOk = (fx2 - hrx >= wb[0] - 1.0 && fx2 + hrx <= wb[2] + 1.0 &&
                    fy2 - hrx >= wb[1] - 1.0 && fy2 + hrx <= wb[3] + 1.0);
      if (!headOk && narrow) headOk = (wb[0] <= fx2 && fx2 <= wb[2] && wb[1] <= fy2 && fy2 <= wb[3]);
      const hx2 = edgeAx * W;
      const hy2 = stAy * H - 187.0 * stSs * m * kx2;
      let hipsOk = (hx2 - hrx >= wb[0] - 1.0 && hx2 + hrx <= wb[2] + 1.0 &&
                    hy2 - hrx >= wb[1] - 1.0 && hy2 + hrx <= wb[3] + 1.0);
      if (!hipsOk && narrow) hipsOk = (wb[0] <= hx2 && hx2 <= wb[2] && wb[1] <= hy2 && hy2 <= wb[3]);
      headOk = headOk && hipsOk;
      return { vis: visx, occ: occx, avis: avisx, aov: aovx, headOk, zoom: stt.zoom, winBox: wb, hbVis: hbv };
    };

    const samplesAll = sampleStates.map(([tt, axx, ayy, sss, ff]) => [tt, [axx, ayy], sss, ff]);
    const primary = [t, [ax, ay], ss, face];
    let mult = 1.0, edge = null;
    if (needsSearch) {
      [mult, edge] = searchActorDecision(evalSample, primary, samplesAll, heroBox, W, H, budget, isOts, Boolean(ctx));
    }
    if (ctx) {
      const [hm, he] = applySolverHysteresis(spec, dur, W, H, t, ax, mult, edge,
        samplesAll[0] || primary, evalSample, budget, Boolean(ctx));
      mult = hm; edge = he;
    }
    return { hide: false, mult, edgeX: edge };
  }

  function resolveAssetAnchor(spec, meta, seedIdx) {
    const zone = String(spec.zone || meta?.zone || "auto");
    const yBand = String(spec.y_band || "mid");
    if (zone === "road_inner") return { x: spec.x != null ? Number(spec.x) : 0.18, y: spec.y != null ? Number(spec.y) : 0.802, parallax: 1.0 };
    if (zone === "road_outer") return { x: spec.x != null ? Number(spec.x) : 0.78, y: spec.y != null ? Number(spec.y) : 0.865, parallax: 1.25 };
    if (zone === "sky") return { x: spec.x != null ? Number(spec.x) : 0.22 + (seedIdx % 4) * 0.19, y: spec.y != null ? Number(spec.y) : 0.14 + (seedIdx % 3) * 0.05, parallax: 0.40 };
    if (zone === "wall") return { x: spec.x != null ? Number(spec.x) : (seedIdx % 2 === 0 ? 0.18 : 0.82), y: spec.y != null ? Number(spec.y) : 0.22, parallax: 0.85 };
    if (zone === "table") return { x: spec.x != null ? Number(spec.x) : 0.76, y: spec.y != null ? Number(spec.y) : 0.655, parallax: 1.0 };
    if (zone === "floor") return { x: spec.x != null ? Number(spec.x) : 0.82, y: spec.y != null ? Number(spec.y) : 0.76, parallax: 1.10 };
    const defY = yBand === "sky" ? 0.17 : yBand === "floor" ? 0.76 : 0.45;
    const parallax = yBand === "sky" ? 0.40 : (spec.layer === "front" ? 1.22 : 1.0);
    return { x: spec.x != null ? Number(spec.x) : 0.20 + (seedIdx % 4) * 0.20, y: spec.y != null ? Number(spec.y) : defY, parallax };
  }

  function evalAssetPose(spec, t, dur, physics, W, H, seedIdx, camDxNorm = 0) {
    const effT = physics === "time_freeze" ? 0.35 : Math.max(0, Number(t) || 0);
    const speed = Number(spec.speed || 1.0) * (physics === "chaos_storm" ? 1.75 : 1.0);
    const phase = seedIdx * 1.47;

    const aid = String(spec.asset || "cloud_fluffy");
    const meta = (global.__VECTOR_ASSETS_META__ && global.__VECTOR_ASSETS_META__[aid]) || {};
    let motion = String(spec.motion || meta.default_motion || "float_bob");
    const anchor = resolveAssetAnchor(spec, meta, seedIdx);

    let mult = Number(spec.size_mult || 1.0);
    if (spec.scale != null && spec.size_mult == null) {
      mult = clamp(Number(spec.scale) / 0.18, 0.45, 2.2);
    }

    const sW = W / 1080.0;
    const sH = H / 1920.0;
    const FALLBACK_DIMS = {
      trex_dinosaur: [720, 580],
      raptor_stalk: [360, 260],
      pterodactyl_fly: [320, 180],
    };
    const fb = FALLBACK_DIMS[aid];
    let wPx = Math.max(10, (meta.w_px || (fb ? fb[0] : 180)) * sW * mult);
    let hPx = Math.max(10, (meta.h_px || (fb ? fb[1] : 140)) * sH * mult);

    let cx = anchor.x * W + camDxNorm * W * (anchor.parallax - 1.0);
    let cy = anchor.y * H;
    let angleDeg = 0;
    let alpha = 1.0;

    const flipEligible = ["car_yellow", "car_teal", "car_sport", "ambulance_flash", "bus_city", "delivery_scooter", "metro_train", "airplane_far", "helicopter_far", "fish_school", "submarine_periscope"].includes(aid);
    const flipX = spec.flip_x != null ? Boolean(spec.flip_x) : ((motion === "drive_rtl" || motion === "drift_rtl") && flipEligible);

    if (physics === "zero_gravity" && ["drive_ltr", "drive_rtl", "sway", "pulse_glow", "flicker"].includes(motion)) {
      motion = "float_bob";
      cy -= H * 0.07;
    }

    if (motion === "drift_ltr") {
      const span = W + wPx * 1.35;
      cx = ((anchor.x * W + effT * 95 * speed * sW) % span) - wPx * 0.67;
      cy += Math.sin(effT * 1.4 + phase) * 14 * sH;
    } else if (motion === "drift_rtl") {
      const span = W + wPx * 1.35;
      cx = W + wPx * 0.67 - ((anchor.x * W + effT * 95 * speed * sW) % span);
      cy += Math.cos(effT * 1.4 + phase) * 14 * sH;
    } else if (motion === "drive_ltr") {
      const span = W + wPx * 1.45;
      cx = ((anchor.x * W + effT * 240 * speed * sW) % span) - wPx * 0.72;
      cy += Math.sin(effT * 18) * 2.2 * sH;
    } else if (motion === "drive_rtl") {
      const span = W + wPx * 1.45;
      cx = W + wPx * 0.72 - ((anchor.x * W + effT * 225 * speed * sW) % span);
      cy += Math.sin(effT * 18) * 2.2 * sH;
    } else if (motion === "float_bob") {
      cx += Math.sin(effT * 1.5 * speed + phase) * 20 * sW;
      cy += Math.sin(effT * 2.2 * speed + phase) * 22 * sH;
      angleDeg = Math.sin(effT * 1.7 * speed + phase) * 8;
    } else if (motion === "fall_diag") {
      const p = (effT * 0.42 * speed + seedIdx * 0.27) % 1.0;
      cx = anchor.x * W + W * 0.35 - p * W * 0.70;
      cy = -hPx * 0.5 + p * (H * 0.78);
      angleDeg = -10 + p * 18;
    } else if (motion === "rain_fall") {
      const p = (effT * 0.65 * speed + seedIdx * 0.23) % 1.0;
      cx = ((anchor.x * W + Math.sin(effT * 1.8 + phase) * 24 * sW) % W + W) % W;
      cy = -hPx * 0.4 + p * (H + hPx * 0.8);
      angleDeg = Math.sin(effT * 3.0 + phase) * 12;
    } else if (motion === "spin_loop") {
      angleDeg = (effT * 95 * speed) % 360;
    } else if (motion === "rise_fade") {
      const p = (effT * 0.45 * speed + seedIdx * 0.31) % 1.0;
      cy -= p * 130 * sH;
      cx += Math.sin(p * 6.28 + phase) * 14 * sW;
      alpha = Math.max(0, Math.sin(p * Math.PI));
    } else if (motion === "rise_loop") {
      const p = (effT * 0.38 * speed + seedIdx * 0.29) % 1.0;
      cy = H * 0.88 - p * (H * 0.96);
      cx += Math.sin(effT * 3.2 + phase) * 12 * sW;
    } else if (motion === "pulse_glow") {
      const pulse = 1.0 + 0.12 * Math.sin(effT * 5.2 * speed + phase);
      wPx *= pulse;
      hPx *= pulse;
      alpha = 0.80 + 0.20 * Math.sin(effT * 5.2 * speed + phase);
    } else if (motion === "flicker") {
      const flick = Math.abs(Math.sin(effT * 9.5 * speed + phase));
      wPx *= 0.93 + 0.14 * flick;
      hPx *= 0.93 + 0.14 * flick;
      alpha = 0.48 + 0.52 * flick;
    } else if (motion === "stalk_march") {
      const step = Math.abs(Math.sin(effT * 4.4 * speed + phase));
      cy -= step * 18 * sH;
      cx += Math.sin(effT * 1.4 * speed + phase) * 26 * sW;
      angleDeg = Math.sin(effT * 4.4 * speed + phase) * 6.5;
    } else if (motion === "swoop_dive") {
      const span = W + wPx * 1.35;
      cx = W + wPx * 0.67 - ((anchor.x * W + effT * 165 * speed * sW) % span);
      cy += Math.sin(effT * 2.8 * speed + phase) * 54 * sH;
      angleDeg = Math.cos(effT * 2.8 * speed + phase) * 14;
    } else if (motion === "orbit") {
      const ang = effT * 1.9 * speed + phase;
      cx += Math.cos(ang) * 56 * sW;
      cy += Math.sin(ang) * 32 * sH;
      angleDeg = (effT * 60 * speed) % 360;
    } else if (motion === "sway") {
      angleDeg = Math.sin(effT * 2.6 * speed + phase) * 9.5;
    }

    if (physics === "chaos_storm") {
      cx += Math.sin(effT * 26 + phase) * 10 * sW;
    }
    return { cx, cy, wPx, hPx, angleDeg, alpha: Math.max(0, Math.min(1, alpha)), flipX };
  }

  function drawAnimatedAssetsLayer(ctx, assets, layer, t, dur, physics, W, H, requestRedraw, camDxNorm = 0) {
    for (let i = 0; i < assets.length; i++) {
      const spec = assets[i];
      if (!spec || !spec.asset) continue;
      if ((spec.layer || "behind") !== layer) continue;
      const pose = evalAssetPose(spec, t, dur, physics, W, H, i, camDxNorm);
      if (pose.alpha <= 0.02) continue;
      const qp = new URLSearchParams();
      if (spec.color_variant) qp.set("color", spec.color_variant);
      if (pose.flipX) qp.set("flip", "1");
      const qs = qp.toString();
      const url = `/api/vector-assets/${encodeURIComponent(spec.asset)}.png${qs ? "?" + qs : ""}`;
      const img = getCachedImage(url, requestRedraw);
      if (!img) continue;
      const mot = String(spec.motion || "");
      if (mot === "floor_carpet") {
        for (let k = 0; k < 11; k++) {
          const fx = (0.07 + ((k * 0.19 + i * 0.11) % 0.86)) * W;
          const fy = (0.76 + ((k * 0.043) % 0.14)) * H;
          const fang = ((k * 47) % 70) - 35 + Math.sin(t * 1.8 + k) * 4;
          ctx.save();
          ctx.globalAlpha = pose.alpha * 0.95;
          ctx.translate(fx, fy);
          ctx.rotate((fang * Math.PI) / 180);
          ctx.drawImage(img, -pose.wPx / 2, -pose.hPx / 2, pose.wPx, pose.hPx);
          ctx.restore();
        }
      } else if (mot === "item_rain") {
        const effT = physics === "time_freeze" ? 0.35 : Math.max(0, t);
        const spd = Number(spec.speed || 1.0);
        for (let k = 0; k < 8; k++) {
          const p = (effT * 0.52 * spd + k * 0.137) % 1.0;
          const rx = ((0.10 + k * 0.115) * W + Math.sin(effT * 2.2 + k) * 26 * (W / 1080.0)) % W;
          const ry = -pose.hPx * 0.4 + p * (H + pose.hPx * 0.8);
          const rang = Math.sin(effT * 3.0 + k * 1.3) * 22;
          ctx.save();
          ctx.globalAlpha = pose.alpha * 0.92;
          ctx.translate(rx, ry);
          ctx.rotate((rang * Math.PI) / 180);
          ctx.drawImage(img, -pose.wPx / 2, -pose.hPx / 2, pose.wPx, pose.hPx);
          ctx.restore();
        }
      } else {
        ctx.save();
        ctx.globalAlpha = pose.alpha;
        ctx.translate(pose.cx, pose.cy);
        if (Math.abs(pose.angleDeg) > 0.3) ctx.rotate((pose.angleDeg * Math.PI) / 180);
        ctx.drawImage(img, -pose.wPx / 2, -pose.hPx / 2, pose.wPx, pose.hPx);
        ctx.restore();
      }
    }
  }

  function easeOutCubic(x) {
    const t = clamp(x, 0, 1);
    return 1 - Math.pow(1 - t, 3);
  }

  function easeOutBack(x, s = 1.70158) {
    const t = clamp(x, 0, 1);
    return 1 + (s + 1) * Math.pow(t - 1, 3) + s * Math.pow(t - 1, 2);
  }

  function easeInOutQuint(x) {
    const t = clamp(x, 0, 1);
    return t < 0.5 ? 16 * Math.pow(t, 5) : 1 - Math.pow(-2 * t + 2, 5) / 2;
  }

  function resolveDiveAnchor(trName, W, H, ax, ay, hx, hy, sScale) {
    const sc = (W / 1080.0) * sScale;
    if (trName === "dive_head") return { x: hx, y: hy };
    if (trName === "dive_chest") return { x: ax, y: ay - 62 * sc };
    if (trName === "dive_stomach") return { x: ax, y: ay - 10 * sc };
    if (trName === "dive_skin_micro") return { x: ax + 24 * sc, y: ay - 46 * sc };
    return { x: W * 0.5, y: H * 0.5 };
  }

  function drawBioWorldFx(ctx, theme, t, W, H, camDxNorm = 0) {
    if (!["inside_brain", "bloodstream", "human_body_inside", "stomach_interior", "lungs_airway", "cellular_micro"].includes(theme)) return;
    const s = W / 1080.0;
    const pxPar = camDxNorm * W * 0.35;
    ctx.save();
    if (theme === "inside_brain") {
      const nodes = [[190, 340], [860, 300], [540, 520], [240, 760], [820, 720], [540, 960], [210, 1240], [840, 1180]];
      for (let k = 0; k < nodes.length - 1; k++) {
        const [x1, y1] = nodes[k], [x2, y2] = nodes[k + 1];
        const p = (t * 1.65 + k * 0.27) % 1.0;
        const sx = (x1 + (x2 - x1) * p) * s - pxPar;
        const sy = (y1 + (y2 - y1) * p - Math.sin(p * Math.PI) * 32) * s;
        const rr = 14 * s;
        ctx.fillStyle = "rgba(167,139,250,0.38)";
        ctx.beginPath(); ctx.arc(sx, sy, rr * 2.1, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = "rgba(253,224,71,0.92)";
        ctx.beginPath(); ctx.arc(sx, sy, rr, 0, Math.PI * 2); ctx.fill();
      }
    } else if (theme === "bloodstream" || theme === "human_body_inside") {
      for (let k = 0; k < 12; k++) {
        const p = (t * (0.26 + (k % 3) * 0.08) + k * 0.13) % 1.0;
        const cx = ((k * 193) % 920 + 80 + Math.sin(t * 2.2 + k) * 28) * s - pxPar * (k % 2 ? 1.2 : 0.7);
        const cy = (p * 1980 - 60) * s;
        const rx = (28 + (k % 3) * 10) * s, ry = rx * 0.65;
        if (k % 5 === 0) {
          ctx.fillStyle = "rgba(250,204,21,0.86)";
          ctx.strokeStyle = INK; ctx.lineWidth = Math.max(1.5, 3 * s);
          ctx.beginPath(); ctx.ellipse(cx, cy, rx * 0.8, ry * 0.8, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        } else {
          ctx.fillStyle = k % 4 !== 0 ? "rgba(239,68,68,0.78)" : "rgba(248,250,252,0.68)";
          ctx.strokeStyle = INK; ctx.lineWidth = Math.max(1.5, 3.5 * s);
          ctx.beginPath(); ctx.ellipse(cx, cy, rx, ry, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        }
      }
    } else if (theme === "stomach_interior") {
      for (let k = 0; k < 12; k++) {
        const bp = (t * 0.55 + k * 0.19) % 1.0;
        const bx = (130 + (k * 83) % 820 + Math.sin(t * 3 + k) * 18) * s - pxPar;
        const by = (1760 - bp * 440) * s;
        const rr = (10 + (k % 4) * 6) * s;
        ctx.fillStyle = k % 4 === 0 ? "rgba(250,204,21,0.82)" : "rgba(190,242,100,0.72)";
        ctx.strokeStyle = INK; ctx.lineWidth = Math.max(1, 2.5 * s);
        ctx.beginPath(); ctx.arc(bx, by, rr, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      }
    } else if (theme === "lungs_airway") {
      for (let k = 0; k < 12; k++) {
        const bp = (t * 0.42 + k * 0.17) % 1.0;
        const bx = (140 + (k * 83) % 800 + Math.sin(t * 2.5 + k) * 24) * s - pxPar;
        const by = (1480 - bp * 1160) * s;
        const rr = (14 + (k % 3) * 8) * s;
        ctx.fillStyle = "rgba(186,230,253,0.58)";
        ctx.strokeStyle = "rgba(224,242,254,0.82)"; ctx.lineWidth = Math.max(1.2, 3 * s);
        ctx.beginPath(); ctx.arc(bx, by, rr, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      }
    } else if (theme === "cellular_micro") {
      for (let k = 0; k < 9; k++) {
        const ang = t * 1.1 + k * 0.72;
        const cx = (540 + Math.cos(ang) * (160 + (k % 3) * 115)) * s - pxPar;
        const cy = (840 + Math.sin(ang * 0.85) * (240 + (k % 4) * 90)) * s;
        const rr = (18 + (k % 3) * 8) * s;
        ctx.fillStyle = "rgba(94,234,212,0.65)";
        ctx.strokeStyle = INK; ctx.lineWidth = Math.max(1.2, 3 * s);
        ctx.beginPath(); ctx.arc(cx, cy, rr, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      }
    }
    ctx.restore();
  }

  function drawScenePropsLayer(ctx, spec, layerName, t, W, H, camDxNorm, requestRedraw) {
    const props = spec.scene_props;
    if (!Array.isArray(props) || !props.length) return;
    const s = W / 1080.0;
    const parMult = layerName === "bg" ? 0.35 : (layerName === "mid" ? 0.75 : 1.35);
    props.forEach((pr, idx) => {
      if (!pr || String(pr.layer || "mid").toLowerCase() !== layerName) return;
      const q = String(pr.query || "").trim();
      if (!q) return;
      const url = q.startsWith("ico__")
        ? `/api/iconify/sprite.png?id=${encodeURIComponent(q)}&size=192`
        : `/api/vector-assets/${encodeURIComponent(q)}.png`;
      const im = getCachedImage(url, requestRedraw);
      if (!im) return;
      let pxNorm = Number(pr.x ?? 0.5);
      const pyNorm = Number(pr.y ?? 0.45);
      let psc = Number(pr.scale ?? 1.0);
      const motion = String(pr.motion || "float").toLowerCase();
      let dx = 0, dy = 0, ang = 0;
      if (motion === "float") { dy = Math.sin(t * 2.4 + idx) * 18 * s; ang = Math.sin(t * 1.6 + idx) * 0.10; }
      else if (motion === "pulse") { psc *= (1 + 0.12 * Math.abs(Math.sin(t * 4 + idx))); }
      else if (motion === "stream_flow") { pxNorm = ((pxNorm + t * 0.22) % 1.2) - 0.1; dy = Math.sin(t * 3 + idx) * 14 * s; }
      else if (motion === "orbit") { dx = Math.cos(t * 2 + idx) * 42 * s; dy = Math.sin(t * 2 + idx) * 28 * s; }
      else if (motion === "shake") { dx = Math.sin(t * 28 + idx) * 8 * s; }
      const metaQ = (global.__VECTOR_ASSETS_META__ && global.__VECTOR_ASSETS_META__[q]) || {};
      const qLow = q.toLowerCase();
      const FB_PROP = { trex_dinosaur: [720, 580], raptor_stalk: [360, 260], pterodactyl_fly: [320, 180] }[qLow];
      const isBig = /(trex|dino|raptor|dragon|whale|elephant|shark|mammoth|rocket|submarine|castle|pyramid)/.test(qLow);
      const wSz = (metaQ.w_px || (FB_PROP ? FB_PROP[0] : (isBig ? 380 : 135))) * psc * s;
      const hSz = (metaQ.h_px || (FB_PROP ? FB_PROP[1] : (isBig ? 380 : 135))) * psc * s;
      const cx = pxNorm * W + dx - camDxNorm * W * parMult;
      const cy = pyNorm * H + dy;
      ctx.save();
      ctx.translate(cx, cy);
      if (Math.abs(ang) > 0.01) ctx.rotate(ang);
      ctx.drawImage(im, -wSz / 2, -hSz / 2, wSz, hSz);
      ctx.restore();
    });
  }

  const CROWD_THEMES = {
    supermarket_pizza: [[0.16, "idle_breathe", "side_right", "#16a34a", 0.52, "apron", "cap", "none"], [0.86, "walk_casual", "side_left", "#38bdf8", 0.50, "casual_tee", "none", "none"]],
    city_street:       [[0.15, "walk_casual", "side_right", "#334155", 0.50, "suit_tie", "glasses", "book_doc"], [0.85, "walk_casual", "side_left", "#f59e0b", 0.50, "casual_tee", "cap", "none"]],
    cyberpunk_alley:   [[0.16, "walk_sneak", "side_right", "#7c3aed", 0.50, "casual_tee", "glasses", "none"], [0.84, "idle_breathe", "side_left", "#06b6d4", 0.50, "hoodie", "none", "smartphone"]],
    nature_park:       [[0.16, "walk_casual", "side_right", "#10b981", 0.50, "casual_tee", "cap", "none"], [0.84, "run_fast", "side_left", "#f59e0b", 0.48, "casual_tee", "headband", "none"]],
    work_office:       [[0.14, "walk_casual", "side_right", "#334155", 0.50, "suit_tie", "glasses", "book_doc"], [0.88, "idle_breathe", "side_left", "#1e3a8a", 0.50, "suit_tie", "none", "coffee_mug"]],
    science_lab:       [[0.86, "idle_breathe", "side_left", "#f8fafc", 0.50, "lab_coat", "glasses", "book_doc"]],
    hospital_room:     [[0.86, "walk_casual", "side_left", "#f8fafc", 0.50, "lab_coat", "none", "book_doc"]],
    school_classroom:  [[0.16, "sit_think", "side_right", "#3b82f6", 0.52, "casual_tee", "glasses", "book_doc"], [0.86, "idle_breathe", "side_left", "#10b981", 0.50, "casual_tee", "none", "none"]],
    dining_room:       [[0.84, "idle_breathe", "side_left", "#1e293b", 0.52, "apron", "none", "coffee_mug"]],
    gym_fitness:       [[0.16, "lift_heavy", "front", "#38bdf8", 0.52, "casual_tee", "headband", "none"], [0.84, "run_fast", "side_left", "#10b981", 0.50, "casual_tee", "headband", "none"]],
    rooftop_skyline:   [[0.18, "idle_breathe", "side_right", "#475569", 0.48, "suit_tie", "none", "none"]],
    subway_train:      [[0.15, "scroll_phone", "side_right", "#334155", 0.52, "suit_tie", "glasses", "smartphone"], [0.85, "idle_breathe", "side_left", "#0ea5e9", 0.50, "casual_tee", "cap", "none"]],
    swimming_pool:     [[0.16, "swim_tread", "side_right", "#38bdf8", 0.50, "casual_tee", "none", "none"], [0.84, "idle_breathe", "side_left", "#f59e0b", 0.50, "casual_tee", "cap", "none"]],
  };

  function drawBgCrowdNpcs(ctx, spec, theme, t, W, H, shotType, sMood, actorX, requestRedraw) {
    const npcs = CROWD_THEMES[theme];
    const txtLow = `${spec.narration || ""} ${spec.director_cue || ""}`.toLowerCase();
    const isLonely = /(trống trải|trống rỗng|cô đơn|một mình|empty|alone|lonely|abandoned|desolate)/.test(txtLow);
    if (!npcs || isLonely || ["extreme_closeup", "closeup", "over_the_shoulder", "silhouette_backlit"].includes(shotType) || ["3am_dark", "backlit_nightmare"].includes(sMood)) return;
    const floorY = WORLD_STAGE_PROFILES[theme]?.floorY ?? 0.74;
    npcs.forEach(([nx, nanim, nface, ncol, nsc, noutfit, nacc, nprop], idx) => {
      const drift = nanim.includes("walk") ? Math.sin(t * 0.45 + idx * 1.7) * 0.03 : 0;
      const effX = clamp(nx + drift, 0.10, 0.90);
      if (Math.abs(effX - actorX) < 0.28) return;
      const npcChar = { archetype: "stickman", species: "human", hoodie_color: ncol, outfit: noutfit, accessory: nacc, eye_style: "dot", facing: nface, scale: nsc, hand_prop: nprop };
      drawStickman(ctx, W, H, nanim, t + idx * 0.9, effX, floorY - 0.04, npcChar, requestRedraw);
    });
  }

  function apply25dRimAndFg(ctx, theme, W, H, ax, ay, hx, hy, sScale, actorMode, diveProg, diveType, isHorizAnim = false) {
    const prof = WORLD_STAGE_PROFILES[theme];
    const s = W / 1080.0;
    const scP = s * sScale;
    let xrayStr = 0;
    if (actorMode === "xray_silhouette") xrayStr = 0.85;
    else if (["dive_head", "dive_chest", "dive_stomach", "dive_skin_micro"].includes(diveType) && diveProg > 0.25) {
      xrayStr = Math.min(0.92, (diveProg - 0.25) / 0.65);
    }
    if (xrayStr > 0.05) {
      ctx.save();
      if (diveType === "dive_head" || actorMode === "xray_silhouette") {
        const rBr = 46 * scP;
        ctx.fillStyle = `rgba(167,139,250,${(0.52 * xrayStr).toFixed(2)})`;
        ctx.strokeStyle = `rgba(56,189,248,${(0.90 * xrayStr).toFixed(2)})`;
        ctx.lineWidth = Math.max(2, 4 * s);
        ctx.beginPath(); ctx.ellipse(hx, hy - 4 * scP, rBr, rBr * 0.82, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      }
      if (diveType === "dive_chest" || diveType === "dive_stomach" || actorMode === "xray_silhouette") {
        const cyO = ay - (diveType === "dive_chest" ? 64 : 14) * scP;
        const rOr = 38 * scP;
        ctx.fillStyle = diveType === "dive_chest"
          ? `rgba(248,113,113,${(0.60 * xrayStr).toFixed(2)})`
          : `rgba(163,230,53,${(0.60 * xrayStr).toFixed(2)})`;
        ctx.strokeStyle = `rgba(255,255,255,${(0.85 * xrayStr).toFixed(2)})`;
        ctx.lineWidth = Math.max(2, 4 * s);
        ctx.beginPath(); ctx.arc(ax, cyO, rOr, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      }
      ctx.restore();
    }
    if (prof) {
      ctx.save();
      if (actorMode !== "hidden" && !isHorizAnim) {
        const rH = 155 * scP;
        ctx.strokeStyle = prof.rim;
        ctx.lineWidth = Math.max(3, 12 * s);
        ctx.beginPath();
        ctx.ellipse(ax, ay - 50 * scP, rH, 170 * scP, 0, 0, Math.PI * 2);
        ctx.stroke();
      }
      ctx.fillStyle = prof.fgRing;
      const bw = 34 * s;
      ctx.fillRect(0, 0, W, bw);
      ctx.fillRect(0, H - bw, W, bw);
      ctx.restore();
    }
  }

  function computeFaceAnchor(anim, t, sx, sy, sScale, W, H, verbCtx = null) {
    const s = (W / 1080.0) * sScale;
    const baseX = W * sx;
    const baseY = H * sy;
    if (!anim || anim === "none") return { hx: baseX, hy: baseY - 187 * s, dyPx: 0 };
    const pose = verbCtx ? computeVerbPose(anim, t, verbCtx) : computePose(anim, t);
    const hipX = baseX + pose.dx * s;
    const hipY = baseY + pose.dy * s;
    const ly = -187 * pose.syMod * s;
    const ca = Math.cos(pose.rot), sa = Math.sin(pose.rot);
    return { hx: hipX - ly * sa, hy: hipY + ly * ca, dyPx: pose.dy * s };
  }

  function resolveFgContainer(spec) {
    const exp = String(spec.fg_container || "auto").toLowerCase();
    if (exp && exp !== "auto") return exp;
    const th = String(spec.world_theme || "").toLowerCase();
    const txt = `${spec.bg_description || ""} ${spec.narration || ""}`.toLowerCase();
    // STRICT rule: only use bathtub when world_theme is bathroom_bathtub (never invent a bathtub for open water / lake / ocean!)
    if (th === "bathroom_bathtub") return "bathtub";
    if (th === "swimming_pool" || /\bswimming pool\b|hồ bơi|bể bơi/.test(txt)) return "pool_edge";
    if (/\bglass tank\b|\bwater tank\b|\baquarium\b|bể kính/.test(txt)) return "glass_tank";
    if (th === "work_office" && ["typing_furious", "drink_coffee", "idle_breathe", "read_shock"].includes(spec.stickman_anim)) return "desk_front";
    if (th === "dining_room") return "dining_front";
    if (th === "bedroom_night" && ["sleep_snore", "exhausted_collapse", "shiver_freeze"].includes(spec.stickman_anim)) return "bed_blanket";
    if (th === "hospital_room" && ["exhausted_collapse", "faint_flat", "sleep_snore"].includes(spec.stickman_anim)) return "hospital_sheet";
    if (th === "prison_cell") return "prison_bars";
    return "none";
  }

  function resolveWaterLevel(spec, fg) {
    const exp = String(spec.water_level || "auto").toLowerCase();
    if (exp && exp !== "auto") return exp;
    const th = String(spec.world_theme || "").toLowerCase();
    const txt = `${spec.bg_description || ""} ${spec.narration || ""}`.toLowerCase();
    if (th === "underwater_ocean" || /\b(underwater|lakebed|seabed|submerged|deep water|drown|drowning)\b|dưới nước|đáy hồ|đáy biển|chìm/.test(txt)) return "full_submerged";
    if (th === "flooded_room") return "waist";
    if (["bathtub", "pool_edge", "glass_tank"].includes(fg)) return "chest";
    if (/\b(soak|soaking|immersed|wading)\b|ngâm mình|ngâm nước/.test(txt)) return "chest";
    return "none";
  }

  function drawBackContainer(ctx, spec, W, H, sx, sy, sScale) {
    const fg = resolveFgContainer(spec);
    const anim = String(spec.stickman_anim || "").toLowerCase();
    const theme = String(spec.world_theme || "").toLowerCase();
    const isSittingChair = ["sit_think", "slump_desk", "typing_furious"].includes(anim) && ["work_office", "bedroom_night", "school_classroom", "dining_room", "server_datacenter"].includes(theme);
    if (fg !== "bathtub" && fg !== "glass_tank" && !isSittingChair) return;
    const s = W / 1080.0;
    const cx = sx * W;
    const groundY = sy * H + 174 * s * sScale;
    const lw = Math.max(2, 5.5 * s);
    if (isSittingChair && fg !== "bathtub" && fg !== "glass_tank") {
      const scC = s * sScale;
      const seatY = sy * H + 52 * scC;
      const fDir = String(spec.facing || "front").toLowerCase();
      const backOff = fDir === "side_right" ? -24 * scC : (fDir === "side_left" ? 24 * scC : 0);
      drawRoundedRect(ctx, cx + backOff - 32 * scC, seatY - 218 * scC, 64 * scC, 34 * scC, 10 * scC, "#1e293b", INK, Math.max(1.5, 4 * scC));
      drawRoundedRect(ctx, cx + backOff - 54 * scC, seatY - 182 * scC, 108 * scC, 172 * scC, 20 * scC, "#334155", INK, Math.max(1.5, 5 * scC));
      drawRoundedRect(ctx, cx - 72 * scC, seatY - 18 * scC, 144 * scC, 32 * scC, 10 * scC, "#1e293b", INK, Math.max(1.5, 4.5 * scC));
      drawRoundedRect(ctx, cx - 10 * scC, seatY + 14 * scC, 20 * scC, Math.max(12, groundY - 18 * scC - (seatY + 14 * scC)), 3 * scC, "#64748b", INK, Math.max(1.5, 4 * scC));
      ctx.strokeStyle = "#1e293b"; ctx.lineWidth = Math.max(2, 8 * scC); ctx.lineCap = "round";
      ctx.beginPath();
      ctx.moveTo(cx, groundY - 22 * scC); ctx.lineTo(cx - 60 * scC, groundY - 6 * scC);
      ctx.moveTo(cx, groundY - 22 * scC); ctx.lineTo(cx + 60 * scC, groundY - 6 * scC);
      ctx.stroke();
      [-60, 0, 60].forEach((wx) => {
        ctx.fillStyle = "#0f172a"; ctx.strokeStyle = INK; ctx.lineWidth = Math.max(1, 3 * scC);
        ctx.beginPath(); ctx.arc(cx + wx * scC, groundY - 5 * scC, 9 * scC, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      });
    }
    if (fg === "bathtub") {
      const tw = 520 * s, th = 240 * s;
      drawRoundedRect(ctx, cx - tw / 2, groundY - th, tw, th, 44 * s, "#d7e4f0", INK, lw);
      drawRoundedRect(ctx, cx - tw / 2 + 22 * s, groundY - th + 20 * s, tw - 44 * s, th - 36 * s, 32 * s, "#b0c6de", null, 0);
      const fx = cx + tw / 2 - 42 * s;
      ctx.fillStyle = "#94a3b8"; ctx.strokeStyle = INK; ctx.lineWidth = lw * 0.7;
      ctx.fillRect(fx - 10 * s, groundY - th - 56 * s, 20 * s, 60 * s);
      ctx.strokeRect(fx - 10 * s, groundY - th - 56 * s, 20 * s, 60 * s);
      drawRoundedRect(ctx, fx - 42 * s, groundY - th - 62 * s, 54 * s, 16 * s, 5 * s, "#cbd5e1", INK, lw * 0.7);
    } else if (fg === "glass_tank") {
      const tw = 440 * s, th = 520 * s;
      ctx.fillStyle = "rgba(14,116,144,0.22)";
      ctx.fillRect(cx - tw / 2, groundY - th, tw, th);
    }
  }

  function drawForegroundOcclusion(ctx, spec, t, W, H, sx, sy, sScale) {
    const fg = resolveFgContainer(spec);
    const wl = resolveWaterLevel(spec, fg);
    if (fg === "none" && wl === "none") return;
    const s = W / 1080.0;
    const cx = sx * W;
    const groundY = sy * H + 174 * s * sScale;
    const actorH = 420 * s * sScale;
    const lw = Math.max(2, 5.5 * s);

    if (wl !== "none") {
      const frac = ({ ankle: 0.16, waist: 0.34, chest: 0.48, neck: 0.58, full_submerged: 1.0 }[wl]) || 0.45;
      const liq = String(spec.liquid_style || "auto").toLowerCase();
      const txt = `${spec.narration || ""}`.toLowerCase();
      let effLiq = liq;
      if (effLiq === "auto") {
        if (/bacteria|infect|germs|vi khuẩn/.test(txt)) effLiq = "murky_bacteria";
        else if (/hypotherm|cold|freez|ice|lạnh/.test(txt)) effLiq = "freezing_ice";
        else if (/boil|hot|steam|nóng/.test(txt)) effLiq = "boiling_steam";
        else if (spec.world_theme === "underwater_ocean") effLiq = "ocean_deep";
        else effLiq = "clean_bath";
      }
      const pal = {
        clean_bath: ["rgba(56,189,248,0.55)", "rgba(186,230,253,0.85)"],
        murky_bacteria: ["rgba(101,163,13,0.60)", "rgba(190,242,100,0.82)"],
        freezing_ice: ["rgba(125,211,252,0.58)", "rgba(240,249,255,0.90)"],
        boiling_steam: ["rgba(249,115,22,0.55)", "rgba(254,215,170,0.85)"],
        ocean_deep: ["rgba(14,116,144,0.62)", "rgba(103,232,249,0.85)"],
        lava_acid: ["rgba(234,88,12,0.68)", "rgba(253,224,71,0.90)"],
      }[effLiq] || ["rgba(56,189,248,0.55)", "rgba(186,230,253,0.85)"];

      if (wl === "full_submerged") {
        ctx.fillStyle = pal[0].replace(/[\d.]+\)$/, "0.35)");
        ctx.fillRect(0, 0, W, H);
      } else {
        const surfY = groundY - actorH * frac;
        const xL = fg === "bathtub" ? cx - 245 * s : (fg === "glass_tank" ? cx - 210 * s : 0);
        const xR = fg === "bathtub" ? cx + 245 * s : (fg === "glass_tank" ? cx + 210 * s : W);
        const botY = (fg === "bathtub" || fg === "glass_tank") ? groundY - 16 * s : H;
        ctx.beginPath();
        for (let k = 0; k <= 16; k++) {
          const px = xL + (xR - xL) * (k / 16);
          const wy = surfY + Math.sin(t * 3.8 + k * 0.7) * 7 * s;
          if (k === 0) ctx.moveTo(px, wy); else ctx.lineTo(px, wy);
        }
        ctx.lineTo(xR, botY); ctx.lineTo(xL, botY); ctx.closePath();
        ctx.fillStyle = pal[0]; ctx.fill();
        ctx.strokeStyle = pal[1]; ctx.lineWidth = Math.max(2, 5 * s);
        ctx.beginPath();
        for (let k = 0; k <= 16; k++) {
          const px = xL + (xR - xL) * (k / 16);
          const wy = surfY + Math.sin(t * 3.8 + k * 0.7) * 7 * s;
          if (k === 0) ctx.moveTo(px, wy); else ctx.lineTo(px, wy);
        }
        ctx.stroke();
      }
    }

    if (fg === "bathtub") {
      const tw = 520 * s, th = 195 * s;
      drawRoundedRect(ctx, cx - tw / 2, groundY - th, tw, th, 36 * s, "#f1f5f9", INK, lw);
      drawRoundedRect(ctx, cx - tw / 2 - 14 * s, groundY - th - 14 * s, tw + 28 * s, 32 * s, 14 * s, "#ffffff", INK, lw);
    } else if (fg === "glass_tank") {
      const tw = 440 * s, th = 520 * s;
      ctx.strokeStyle = "#334155"; ctx.lineWidth = lw + 1;
      ctx.strokeRect(cx - tw / 2, groundY - th, tw, th);
    } else if (fg === "desk_front" || fg === "dining_front") {
      const deskY = groundY - 160 * s, tw = 520 * s;
      drawRoundedRect(ctx, cx - tw / 2, deskY, tw, 24 * s, 6 * s, fg === "desk_front" ? "#c48a58" : "#9a5b36", INK, lw);
      if (fg === "desk_front") {
        drawRoundedRect(ctx, cx - 85 * s, deskY - 102 * s, 170 * s, 90 * s, 8 * s, "#1e293b", INK, lw);
      }
    } else if (fg === "bed_blanket" || fg === "hospital_sheet") {
      const col = fg === "bed_blanket" ? "#e11d48" : "#38bdf8";
      drawRoundedRect(ctx, cx - 175 * s, groundY - 145 * s, 350 * s, 145 * s, 22 * s, col, INK, lw);
      drawRoundedRect(ctx, cx - 175 * s, groundY - 145 * s, 350 * s, 28 * s, 12 * s, "#f8fafc", INK, lw * 0.8);
    } else if (fg === "prison_bars") {
      ctx.fillStyle = "rgba(71,85,105,0.9)"; ctx.strokeStyle = INK; ctx.lineWidth = lw * 0.7;
      for (let bx = 120 * s; bx < W; bx += 180 * s) {
        ctx.fillRect(bx - 10 * s, 0, 20 * s, H); ctx.strokeRect(bx - 10 * s, 0, 20 * s, H);
      }
    }
  }

  function resolveVisualCalloutJs(spec) {
    const exp = String(spec.visual_callout || "auto").toLowerCase();
    if (exp && exp !== "auto") return exp;
    const t = `${spec.title || ""} ${spec.narration || ""}`.toLowerCase();
    if (/\b(boil|boiling|saliva)\b|sôi/.test(t)) return "boiling_blood";
    if (/\b(scorching sun|shadow side|minus one hundred|-100)\b/.test(t)) return "temp_split_extreme";
    if (/\b(twice its normal size|stretch|swell|expand)\b|phình to|gấp đôi/.test(t)) return "body_swell_2x";
    if (/\b(oxygen starvation|no oxygen|zero oxygen|0%)\b|hết oxy|thiếu oxy/.test(t)) return "oxygen_zero";
    if (/\b(radiation|vaporize|stardust|atoms)\b|phóng xạ|bụi sao/.test(t)) return "radiation_atoms";
    if (/\b(dehydrat|thirst|no water)\b|mất nước/.test(t)) return "dehydration_dry";
    if (/\b(bacteria|infection|pores|germs)\b|vi khuẩn/.test(t)) return "bacteria_pores";
    if (/\b(hypotherm|freezing|cold water|body heat)\b|hạ thân nhiệt/.test(t)) return "temp_drop_cold";
    if (/\b(wrinkle|wrinkled|wrinkling)\b|nhăn nheo/.test(t)) return "skin_wrinkle";
    if (/\b(heart|heartbeat|bpm|pulse)\b|nhịp tim/.test(t)) return "heart_bpm_spike";
    if (/\b(brain|hallucinat)\b|bộ não/.test(t)) return "brain_overload";
    return "none";
  }

  function extractSmartMetricHudJs(txt) {
    const mDay = txt.match(/\b(?:day|ngày)\s*#?\s*(\d+)\b/i);
    if (mDay) return `DAY ${String(mDay[1]).padStart(2, "0")}`;
    const mHr = txt.match(/\b(\d+)\s*(?:hours?|hrs?|giờ)\b/i);
    if (mHr) return `${mHr[1]} HRS`;
    const mSec = txt.match(/\b(\d+|fifteen|ten|thirty|five)\s*(?:seconds?|secs?|giây)\b/i);
    if (mSec) {
      const wmap = { fifteen: "15", ten: "10", thirty: "30", five: "5" };
      return `${wmap[mSec[1].toLowerCase()] || mSec[1]} SEC`;
    }
    if (/\b(?:millions?\s+of\s+years|triệu\s+năm)\b/i.test(txt)) return "1M+ YRS";
    if (/\b(?:minus\s+one\s+hundred|-100\s*°?c)\b/i.test(txt)) return "-100°C";
    if (/\b(?:twice\s+its\s+normal\s+size|2x|gấp\s+đôi)\b/i.test(txt)) return "2X SIZE";
    if (/\b(?:zero\s+atmospheric\s+pressure|0\s*atm)\b/i.test(txt)) return "0 ATM";
    if (/\b(?:oxygen\s+starvation|0%\s*o2|hết\s+oxy)\b/i.test(txt)) return "0% O2";
    return null;
  }

  function drawVisualCallout(ctx, spec, t, W, H, sx, sy, sScale) {
    const cid = resolveVisualCalloutJs(spec);
    const txt = `${spec.title || ""} ${spec.narration || ""}`;
    const hudLabel = extractSmartMetricHudJs(txt);
    const s = W / 1080.0;
    if (hudLabel) {
      drawRoundedRect(ctx, 64 * s, 118 * s, 200 * s, 62 * s, 12 * s, "rgba(15,23,42,0.92)", "#38bdf8", Math.max(1.5, 3.5 * s));
      ctx.fillStyle = "#f8fafc";
      ctx.font = `700 ${Math.round(26 * s)}px "JetBrains Mono", monospace`;
      ctx.textAlign = "center"; ctx.textBaseline = "middle";
      ctx.fillText(hudLabel, 164 * s, 149 * s);
    }
    if (!cid || cid === "none") return;
    const actionLocks = new Set(["walk_stagger", "walk_sneak", "walk_casual", "run_fast", "dodge_lean", "jump_leap", "backflip_spin", "slump_desk", "lie_flat_floor", "kneel_plead", "faint_flat", "exhausted_collapse", "crawl_ground"]);
    if (actionLocks.has(spec.stickman_anim) || ["closeup", "extreme_closeup", "over_the_shoulder", "silhouette_backlit"].includes(spec.shot_type)) {
      return;
    }
    const ax = sx * W;
    const bx = ax <= W * 0.55 ? W * 0.78 : W * 0.22;
    const by = H * 0.30 + Math.sin(t * 2.4) * 8 * s;
    const br = 96 * s;
    ctx.fillStyle = "#0f172a"; ctx.strokeStyle = "#38bdf8"; ctx.lineWidth = Math.max(2, 5 * s);
    ctx.beginPath(); ctx.arc(bx, by, br, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
    ctx.fillStyle = cid.includes("bacteria") ? "#84cc16" : (cid.includes("temp_drop") || cid.includes("dehydrat")) ? "#38bdf8" : (cid.includes("heart") || cid.includes("boil") || cid.includes("oxygen")) ? "#ef4444" : "#fbbf24";
    ctx.beginPath(); ctx.arc(bx, by, br * 0.38, 0, Math.PI * 2); ctx.fill();
  }

  // ── 3. UNIFIED 3-STAGE COMPOSITOR RENDERER ────────────────────────────────
  function renderFrame(canvas, spec, t, requestRedraw) {
    const ctx = canvas.getContext("2d");
    const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
    const logW = spec.logicalWidth || 180;
    const logH = spec.logicalHeight || 320;
    const targetW = Math.round(logW * dpr);
    const targetH = Math.round(logH * dpr);
    if (canvas.width !== targetW || canvas.height !== targetH) {
      canvas.width = targetW;
      canvas.height = targetH;
    }

    ctx.save();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, targetW, targetH);

    if (spec.mode === "actor_stage") {
      makeVGrad(ctx, targetW, targetH, "#131620", "#191e2c", "#0f1118", 0.72);
      ctx.strokeStyle = "rgba(255,255,255,0.06)";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(0, targetH * 0.79);
      ctx.lineTo(targetW, targetH * 0.79);
      ctx.stroke();
      // Loop one-shot anims: absolute time froze the actor on the decay tail
      // after ~1s. t % cycle replays the action from the start each cycle.
      const cycle = animCycleSeconds(spec.anim || "idle_breathe");
      const loopT = cycle ? (Math.max(0, t) % cycle) : Math.max(0, t);
      drawStickman(ctx, targetW * 2.2, targetH * 1.45, spec.anim || "idle_breathe", loopT, 0.227, 0.455, spec.character || {}, requestRedraw);
      ctx.restore();
      return;
    }

    // Node 05 Shot 9:16 3-Stage Compositor
    const W = targetW, H = targetH;
    const dur = Math.max(1.0, Number(spec.duration_s || 4.0));
    const localT = spec.overrideLocalT != null ? clamp(Number(spec.overrideLocalT), 0, dur) : (t % dur);
    const prog = clamp(localT / dur, 0, 1);
    const startX = Number(spec.stickman_x ?? 0.5);
    const startY = Number(spec.stickman_y ?? 0.67);
    const endX = spec.stickman_end_x != null ? Number(spec.stickman_end_x) : startX;
    const endY = spec.stickman_end_y != null ? Number(spec.stickman_end_y) : startY;
    const pathProg = easeOutCubic(prog);
    let sx = startX + (endX - startX) * pathProg;
    let sy = startY + (endY - startY) * pathProg;
    // DRAWPATH-D: effective anim + verb driver (mirrors
    // render_unified_2d_frame). No shot_spec -> both are inert and
    // the preview below is exactly the old behaviour.
    let anim = resolveEffectiveAnim(spec.stickman_anim || "idle_breathe", specCharacterAction(spec));
    const verbCtx = buildVerbContext(spec, anim, dur);
    const shotType = spec.shot_type || "medium";
    const camMotion = spec.camera_motion || "zoom_in";
    const camFx = spec.camera_fx || "auto";
    const trIn = spec.transition_in || "cut_clean";
    const trOut = spec.transition_out || "cut_clean";
    const physics = spec.world_physics || "normal";
    const sTheme = String(spec.world_theme || "city_street").toLowerCase();

    const effT = (camMotion === "freeze_punch" && prog >= 0.35 && prog <= 0.55) ? (dur * 0.35) : localT;
    const rawScale = Number(spec.character?.scale || spec.stickman_scale || 1.05);
    let sScale = getSceneActorScale(sTheme, rawScale, shotType);
    let facing = String(spec.facing || "auto").toLowerCase();
    const hasFgLock = spec.fg_container && !["none", "auto"].includes(spec.fg_container);

    // True Multi-Angle Stage Perspective & Facing (Calibrated for 1080x1920 head=118px)
    if (shotType === "extreme_closeup") {
      sScale *= 1.15;
    } else if (shotType === "closeup") {
      sScale *= 1.08;
    } else if (shotType === "medium") {
      sScale *= 1.16;
    } else if (shotType === "wide") {
      sScale = Math.max(sScale * 0.68, 0.58);
      if (!hasFgLock && !["freefall", "fly_sky"].includes(anim)) sy = Math.max(sy, 0.75);
    } else if (shotType === "over_the_shoulder" && !hasFgLock) {
      if (anim === "slump_desk") {
        sx = 0.48; sy = 0.72;
        sScale *= 1.45;
        facing = "back_ots";
      } else {
        sx = 0.28; sy = 0.84;
        sScale = Math.max(sScale * 1.95, 1.75);
        facing = "back_ots";
      }
    } else if (shotType === "silhouette_backlit") {
      sScale *= 1.32;
      facing = "silhouette";
    } else if (shotType === "worm_eye_up" || shotType === "low_angle") {
      sScale *= (shotType === "worm_eye_up" ? 1.72 : 1.38);
      if (!hasFgLock && !["freefall", "fly_sky"].includes(anim)) sy = Math.max(sy, shotType === "worm_eye_up" ? 0.82 : 0.77);
    } else if (shotType === "bird_eye_down" || shotType === "high_angle") {
      sScale *= (shotType === "bird_eye_down" ? 0.72 : 0.80);
      if (!hasFgLock && !["freefall", "fall_tumble", "fly_sky", "float_panic"].includes(anim)) {
        sy = Math.max(0.60, Math.min(0.72, sy));
      }
    } else if (shotType === "rule_thirds_left" && !hasFgLock) {
      sx = Math.min(sx, 0.34);
      sScale *= 1.18;
      if (facing === "auto") facing = "side_right";
    } else if (shotType === "rule_thirds_right" && !hasFgLock) {
      sx = Math.max(sx, 0.66);
      sScale *= 1.18;
      if (facing === "auto") facing = "side_left";
    }
    if (facing === "auto") {
      facing = Math.abs(endX - startX) > 0.08
        ? (endX > startX ? "side_right" : "side_left")
        : String(spec.character?.facing || "front").toLowerCase();
    }

    const stageProf = WORLD_STAGE_PROFILES[sTheme];
    if (
      stageProf && !hasFgLock &&
      !["over_the_shoulder", "bird_eye_down", "high_angle", "wide"].includes(shotType) &&
      !["freefall", "fly_sky", "float_panic", "none"].includes(anim) &&
      Math.abs(endY - startY) < 0.04
    ) {
      const tgtSy = Math.max(0.56, stageProf.floorY - 0.16 * sScale);
      sy = sy * 0.35 + tgtSy * 0.65;
    }

    // Hero-actor adjustment (see resolveHeroActorAdjustment): the
    // per-frame solver path. The ctx carries this frame's exact
    // anchor/face/scale (after every shot-type override and the
    // grounding snap above), so the solver judges the window the
    // camera will actually crop; the edge is applied AFTER all
    // anchor overrides. The face is recomputed after the decision,
    // as in render_unified_2d_frame.
    const facePre = computeFaceAnchor(anim, effT, sx, sy, sScale, W, H, verbCtx);
    const heroAdj = resolveHeroActorAdjustment(spec, {
      t: localT, dur, actorXY: [sx, sy], faceXY: [facePre.hx, facePre.hy],
      sScale, stageSize: [W, H], anim, effT,
    });
    if (heroAdj.edgeX != null && !hasFgLock) sx = heroAdj.edgeX;
    if (heroAdj.mult !== 1) sScale *= heroAdj.mult;

    const face = computeFaceAnchor(anim, effT, sx, sy, sScale, W, H, verbCtx);
    const ax = sx * W;
    const ay = sy * H;
    const hx = face.hx, hy = face.hy;

    const sW = W / 1080.0;
    let baseZoom = 1.18;
    let focusX = ax;
    let focusY = hy + 95 * sW;
    let tilt = 0;

    if (shotType === "extreme_closeup") {
      baseZoom = 3.55; focusX = hx; focusY = hy - 2 * sW;
    } else if (shotType === "closeup") {
      baseZoom = 2.35; focusX = hx; focusY = hy + 18 * sW;
    } else if (shotType === "wide") {
      baseZoom = 1.00; focusX = W * 0.5; focusY = H * 0.50;
    } else if (shotType === "over_the_shoulder") {
      baseZoom = 1.10; focusX = W * 0.52; focusY = H * 0.50;
    } else if (shotType === "silhouette_backlit") {
      baseZoom = 1.18; focusX = ax; focusY = hy + 70 * sW;
    } else if (shotType === "low_angle") {
      baseZoom = 1.22; focusX = ax; focusY = hy + 135 * sW; tilt = 0.078;
    } else if (shotType === "worm_eye_up") {
      baseZoom = 1.34; focusX = ax; focusY = hy + 180 * sW; tilt = 0.078;
    } else if (shotType === "high_angle") {
      baseZoom = 1.08; focusX = W * 0.5; focusY = hy + 10 * sW; tilt = -0.060;
    } else if (shotType === "bird_eye_down") {
      baseZoom = 1.24; focusX = ax; focusY = hy - 35 * sW; tilt = -0.078;
    } else if (shotType === "rule_thirds_left") {
      baseZoom = 1.24; focusX = Math.min(W * 0.78, ax + W * 0.14); focusY = hy + 72 * sW;
    } else if (shotType === "rule_thirds_right") {
      baseZoom = 1.24; focusX = Math.max(W * 0.22, ax - W * 0.14); focusY = hy + 72 * sW;
    } else if (shotType === "tracking") {
      baseZoom = 1.24; focusX = ax; focusY = hy + 85 * sW;
    } else if (shotType === "dutch_zoom") {
      baseZoom = 1.44; focusX = hx; focusY = hy + 36 * sW; tilt = -0.183;
    }

    let motionMult = 1.0;
    let camDxNorm = 0.0;
    let isSnapMoment = false;
    if (camMotion === "zoom_in") {
      motionMult = 1.0 + 0.28 * easeOutCubic(prog);
    } else if (camMotion === "zoom_in_fast") {
      motionMult = 1.0 + 0.40 * easeOutBack(clamp(localT / 0.36, 0, 1));
    } else if (camMotion === "zoom_out") {
      motionMult = 1.34 - 0.34 * easeOutCubic(prog);
    } else if (camMotion === "zoom_out_fast") {
      motionMult = 1.46 - 0.46 * easeOutCubic(clamp(localT / 0.38, 0, 1));
    } else if (camMotion === "zoom_pulse") {
      motionMult = 1.06 + 0.16 * Math.abs(Math.sin(localT * 3.4));
    } else if (camMotion === "shake" || physics === "chaos_storm") {
      const decay = Math.exp(-localT * 2.2);
      motionMult = 1.14 + 0.10 * decay;
      focusX += 18 * Math.sin(localT * 42) * decay * sW;
      focusY += 12 * Math.cos(localT * 48) * decay * sW;
    } else if (camMotion === "pan_left") {
      motionMult = 1.12;
      camDxNorm = (0.5 - easeOutCubic(prog)) * 0.175;
      focusX += camDxNorm * W;
    } else if (camMotion === "pan_right") {
      motionMult = 1.12;
      camDxNorm = (easeOutCubic(prog) - 0.5) * 0.175;
      focusX += camDxNorm * W;
    } else if (camMotion === "face_snap_zoom") {
      if (prog < 0.36) {
        motionMult = 1.0 + 0.04 * (prog / 0.36);
      } else if (prog < 0.45) {
        const sp = easeOutBack((prog - 0.36) / 0.09);
        motionMult = 1.04 + 0.58 * sp;
        focusX = focusX * (1 - sp) + hx * sp;
        focusY = focusY * (1 - sp) + (hy + 12 * sW) * sp;
        tilt -= 0.049 * sp;
        isSnapMoment = true;
      } else {
        motionMult = 1.62 + 0.08 * ((prog - 0.45) / 0.55);
        focusX = hx; focusY = hy + 12 * sW; tilt -= 0.049;
      }
    } else if (camMotion === "double_punch") {
      if (prog < 0.35) {
        motionMult = 1.0 + 0.06 * (prog / 0.35);
      } else if (prog < 0.70) {
        const sp = easeOutBack(clamp((prog - 0.35) / 0.08, 0, 1));
        motionMult = 1.06 + 0.22 * sp;
        focusX = focusX * (1 - 0.5 * sp) + hx * (0.5 * sp);
        focusY = focusY * (1 - 0.5 * sp) + (hy + 30 * sW) * (0.5 * sp);
        isSnapMoment = (prog - 0.35) < 0.08;
      } else {
        const sp = easeOutBack(clamp((prog - 0.70) / 0.08, 0, 1));
        motionMult = 1.28 + 0.26 * sp;
        focusX = hx; focusY = hy + 20 * sW;
        isSnapMoment = (prog - 0.70) < 0.08;
      }
    } else if (camMotion === "freeze_punch") {
      if (prog >= 0.35 && prog <= 0.55) {
        const sp = easeOutBack(clamp((prog - 0.35) / 0.06, 0, 1));
        motionMult = 1.0 + 0.52 * sp;
        focusX = hx; focusY = hy + 15 * sW;
        isSnapMoment = true;
      } else if (prog > 0.55) {
        const sp = 1 - easeOutCubic(clamp((prog - 0.55) / 0.10, 0, 1));
        motionMult = 1.0 + 0.52 * sp;
      }
    } else if (camMotion === "handheld_cinematic") {
      motionMult = 1.06 + 0.14 * easeOutCubic(prog);
      focusX += (16 * Math.sin(localT * 1.9) + 8 * Math.sin(localT * 4.3)) * sW;
      focusY += (12 * Math.cos(localT * 2.3) + 5 * Math.sin(localT * 5.1)) * sW;
    }

    if (shotType === "tracking") camDxNorm = 0.055 * Math.sin(effT * 2.2);

    // Targeted Anatomical Dive & Matched-Momentum Transitions (In + Out)
    const DIVE_IN_TYPES = ["dive_head", "dive_chest", "dive_stomach", "dive_skin_micro", "zoom_out_reveal"];
    const DIVE_OUT_TYPES = ["dive_head", "dive_chest", "dive_stomach", "dive_skin_micro"];
    const trWin = (DIVE_IN_TYPES.includes(trIn) || trIn === "pull_out_body") ? 0.34 : 0.18;
    const trOutWin = (DIVE_OUT_TYPES.includes(trOut) || trOut === "pull_out_body") ? 0.36 : 0.18;
    let flashTrAlpha = 0;
    let irisFrac = null;
    let diveZoomCap = 1.0;
    let divePOut = 0;

    if (localT < trWin && trIn !== "cut_clean" && trIn !== "auto") {
      const pIn = 1 - easeOutCubic(localT / trWin);
      if (DIVE_IN_TYPES.includes(trIn)) {
        motionMult *= (1 + 0.92 * Math.pow(pIn, 1.4));
        flashTrAlpha = 0.28 * pIn;
        diveZoomCap = Math.max(diveZoomCap, 3.2);
      } else if (trIn === "pull_out_body") {
        motionMult *= (1 + 1.85 * Math.pow(pIn, 1.5));
        diveZoomCap = Math.max(diveZoomCap, 4.2);
      } else if (trIn === "zoom_through") motionMult *= (1 + 0.55 * pIn);
      else if (trIn === "whip_pan_left") focusX += 380 * pIn * sW;
      else if (trIn === "whip_pan_right") focusX -= 380 * pIn * sW;
      else if (trIn === "flash_cut") flashTrAlpha = 0.85 * pIn;
      else if (trIn === "iris_wipe") irisFrac = 1 - pIn;
    }

    const rem = dur - localT;
    if (rem < trOutWin && trOut !== "cut_clean" && trOut !== "auto") {
      const pOut = easeInOutQuint(1 - clamp(rem / trOutWin, 0, 1));
      if (DIVE_OUT_TYPES.includes(trOut)) {
        divePOut = pOut;
        const anc = resolveDiveAnchor(trOut, W, H, ax, ay, hx, hy, sScale);
        focusX = focusX * (1 - pOut) + anc.x * pOut;
        focusY = focusY * (1 - pOut) + anc.y * pOut;
        motionMult *= (1 + 4.2 * Math.pow(pOut, 1.65));
        diveZoomCap = trOut === "dive_skin_micro" ? 6.2 : 5.6;
        if (pOut > 0.32) isSnapMoment = true;
        if (pOut > 0.78) flashTrAlpha = Math.max(flashTrAlpha, 0.22 * ((pOut - 0.78) / 0.22));
      } else if (trOut === "pull_out_body") {
        irisFrac = Math.max(0.05, 1 - 0.88 * pOut);
        motionMult *= Math.max(0.65, 1 - 0.28 * pOut);
      } else if (trOut === "zoom_through") motionMult *= (1 + 0.65 * pOut);
      else if (trOut === "whip_pan_left") focusX -= 380 * pOut * sW;
      else if (trOut === "whip_pan_right") focusX += 380 * pOut * sW;
      else if (trOut === "flash_cut") flashTrAlpha = Math.max(flashTrAlpha, 0.78 * pOut);
      else if (trOut === "iris_wipe") irisFrac = Math.max(0.02, 1 - pOut);
    }

    let actorMode = String(spec.actor_mode || "auto").toLowerCase();
    if (actorMode === "auto" && ["inside_brain", "bloodstream", "stomach_interior", "lungs_airway", "cellular_micro"].includes(sTheme) && String(spec.stickman_anim || "") === "none") {
      actorMode = "hidden";
    }
    const actorVisible = !!(anim && anim !== "none" && actorMode !== "hidden" && !heroAdj.hide);
    if (!actorVisible) {
      baseZoom = Math.min(baseZoom, 1.16);
      focusX = focusX * 0.2 + (W * 0.50) * 0.8;
      focusY = focusY * 0.2 + (H * 0.48) * 0.8;
    }
    const baseMaxZoom = !actorVisible ? 1.24 : (shotType === "extreme_closeup" ? 4.20 : (shotType === "closeup" ? 2.85 : (["face_snap_zoom", "freeze_punch", "double_punch"].includes(camMotion) ? 2.25 : 1.95)));
    const maxZoom = Math.max(baseMaxZoom, diveZoomCap);
    let zoom = clamp(baseZoom * motionMult, 1.0, maxZoom);
    if (Math.abs(tilt) > 0.01) zoom = Math.max(zoom, 1.32);

    // Apply Camera transform around viewport center (correct boundary clamping so zoom never clips out-of-frame!)
    const halfViewW = (W * 0.5) / zoom;
    const halfViewH = (H * 0.5) / zoom;
    const clampedFx = clamp(focusX, halfViewW, W - halfViewW);
    const clampedFy = clamp(focusY, halfViewH, H - halfViewH);
    ctx.save();
    ctx.translate(W / 2, H / 2);
    ctx.rotate(tilt);
    ctx.scale(zoom, zoom);
    ctx.translate(-clampedFx, -clampedFy);

    // Stage 1: Static BG + Animated SVG Assets + World Physics
    const bgUrl = spec.bg_url;
    const loadedImg = bgUrl ? getCachedImage(bgUrl, requestRedraw) : null;
    if (loadedImg) {
      const ratio = Math.max(W / loadedImg.width, H / loadedImg.height);
      const dw = loadedImg.width * ratio;
      const dh = loadedImg.height * ratio;
      ctx.drawImage(loadedImg, (W - dw) / 2, (H - dh) / 2, dw, dh);
    } else {
      const backdrop = getStaticBackdrop(spec.world_theme || "city_street", W, H);
      ctx.drawImage(backdrop, 0, 0);
    }
    const animAssets = Array.isArray(spec.animated_assets) ? spec.animated_assets : [];
    if (animAssets.length && spec.bg_mode !== "uploaded_video") {
      drawScenePropsLayer(ctx, spec, "bg", effT, W, H, camDxNorm, requestRedraw);
      drawAnimatedAssetsLayer(ctx, animAssets, "behind", effT, dur, physics, W, H, requestRedraw, camDxNorm);
    } else {
      drawScenePropsLayer(ctx, spec, "bg", effT, W, H, camDxNorm, requestRedraw);
    }
    drawBioWorldFx(ctx, sTheme, effT, W, H, camDxNorm);
    drawPhysicsAndParticles(ctx, W, H, physics, effT, sx);
    if (animAssets.length && spec.bg_mode !== "uploaded_video") {
      drawAnimatedAssetsLayer(ctx, animAssets, "front", effT, dur, physics, W, H, requestRedraw, camDxNorm);
    }
    drawScenePropsLayer(ctx, spec, "mid", effT, W, H, camDxNorm, requestRedraw);

    // Stage 2: 4-Plane Sandwich + Auto Relighting + Bone-Anchored Story FX + Darkness Spotlight + 2.5D Rim
    const storyFx = Array.isArray(spec.story_fx) ? spec.story_fx : [];
    const sMood = String(spec.lighting_mood || "auto").toLowerCase();
    const sScalePx = (W / 1080.0) * sScale;
    const showActor = actorVisible;

    if (showActor) {
      drawBgCrowdNpcs(ctx, spec, sTheme, effT, W, H, shotType, sMood, sx, requestRedraw);
      drawBackContainer(ctx, spec, W, H, sx, sy, sScale);
      if (storyFx.includes("looming_claw_shadow")) {
        const shCx = ax + (56 + 18 * Math.sin(effT * 2.2)) * sScalePx;
        const shTop = Math.max(24 * sW, hy - 320 * sScalePx);
        const shBot = sy * H + 172 * sScalePx;
        ctx.save();
        ctx.fillStyle = "rgba(10,7,20,0.78)";
        ctx.beginPath();
        ctx.moveTo(shCx - 135 * sScalePx, shBot);
        ctx.lineTo(shCx - 165 * sScalePx, shTop + 190 * sScalePx);
        ctx.lineTo(shCx - 75 * sScalePx, shTop + 55 * sScalePx);
        ctx.lineTo(shCx + 75 * sScalePx, shTop + 55 * sScalePx);
        ctx.lineTo(shCx + 175 * sScalePx, shTop + 190 * sScalePx);
        ctx.lineTo(shCx + 135 * sScalePx, shBot);
        ctx.closePath();
        ctx.fill();
        ctx.beginPath();
        ctx.ellipse(shCx, shTop + 40 * sScalePx, 72 * sScalePx, 64 * sScalePx, 0, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = "rgba(239,68,68,0.92)";
        ctx.beginPath();
        ctx.arc(shCx - 22 * sScalePx, shTop + 28 * sScalePx, 9 * sScalePx, 0, Math.PI * 2);
        ctx.arc(shCx + 22 * sScalePx, shTop + 28 * sScalePx, 9 * sScalePx, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
      }

      const effCharBase = Object.assign({}, spec.character || {}, spec.character_override || {});
      const rawHoodie = effCharBase.body_color || effCharBase.hoodie_color || "#e8263e";
      let effHoodie = rawHoodie;
      if (facing === "silhouette") {
        effHoodie = "#0b0e1a";
      } else if (sTheme === "pitch_black_void" || storyFx.includes("spotlight_darkness")) {
        effHoodie = shadeHex(rawHoodie, 0.68);
      } else if (sTheme === "haunted_mansion" || sMood === "starry_night") {
        effHoodie = shadeHex(rawHoodie, 0.84);
      }
      // Silhouette guard (mirrors render_unified_2d_frame): a "silhouette"
      // facing only renders on dedicated silhouette shots/modes; on wide /
      // top-down shots degrade to the default facing.
      if ((shotType === "wide" || shotType === "bird_eye_down") && facing === "silhouette" && actorMode !== "xray_silhouette") {
        facing = String(spec.character?.facing || "front").toLowerCase();
        if (!["front", "side_right", "side_left", "back_ots"].includes(facing)) facing = "front";
      }
      const scaledChar = Object.assign({}, effCharBase, {
        scale: sScale,
        body_state: spec.body_state || "normal",
        eye_state: spec.eye_state || effCharBase.eye_state || "",
        phone_glow: spec.phone_glow != null ? !!spec.phone_glow : !!effCharBase.phone_glow,
        lighting_mood: sMood,
        hand_prop: spec.hand_prop || "auto",
        narration: `${spec.title || ""} ${spec.narration || ""} ${spec.action_description || ""}`,
        rig_attachments: spec.rig_attachments || {},
        facing: actorMode === "xray_silhouette" ? "silhouette" : facing,
        hoodie_color: effHoodie,
      });
      drawStickman(ctx, W, H, anim, effT, sx, sy, scaledChar, requestRedraw, verbCtx);

      if (storyFx.includes("frost_breath")) {
        for (let k = 0; k < 4; k++) {
          const pb = (effT * 0.95 + k * 0.25) % 1.0;
          const bx = hx + (26 + pb * 92) * sScalePx;
          const by = hy + (14 - pb * 34 + Math.sin(effT * 5 + k) * 6) * sScalePx;
          const br = (12 + pb * 28) * sScalePx;
          ctx.fillStyle = `rgba(224,242,254,${(0.72 * (1 - pb)).toFixed(2)})`;
          ctx.beginPath();
          ctx.ellipse(bx, by, br, br * 0.72, 0, 0, Math.PI * 2);
          ctx.fill();
        }
      }
      if (storyFx.includes("whisper_waves")) {
        ctx.strokeStyle = "rgba(192,132,252,0.78)";
        ctx.lineWidth = Math.max(1.5, 4 * sScalePx);
        for (const side of [-1, 1]) {
          for (let r = 0; r < 3; r++) {
            const pr = (58 + r * 34 - ((effT * 48) % 34)) * sScalePx;
            ctx.beginPath();
            ctx.arc(hx + side * 42 * sScalePx, hy, Math.max(8, pr), side < 0 ? 2.35 : -0.78, side < 0 ? 3.92 : 0.78);
            ctx.stroke();
          }
        }
      }
      if (storyFx.includes("ankle_grab_hands")) {
        const ankY = sy * H + 158 * sScalePx;
        ctx.fillStyle = "rgba(8,10,18,0.92)";
        ctx.beginPath();
        ctx.ellipse(ax, ankY + 14 * sScalePx, 95 * sScalePx, 13 * sScalePx, 0, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = "rgba(165,243,252,0.88)";
        ctx.strokeStyle = INK;
        ctx.lineWidth = Math.max(1.5, 3.5 * sScalePx);
        for (const side of [-1, 1]) {
          const gx = ax + side * 28 * sScalePx;
          const reach = 8 * Math.sin(effT * 9 + side) * sScalePx;
          ctx.beginPath();
          ctx.roundRect(gx - 14 * sScalePx, ankY - 46 * sScalePx + reach, 28 * sScalePx, 62 * sScalePx, 8 * sScalePx);
          ctx.fill();
          ctx.stroke();
        }
      }
    }
    apply25dRimAndFg(ctx, sTheme, W, H, ax, ay, hx, hy, sScale, actorMode, divePOut, trOut, ["lie_flat_floor", "faint_flat", "crawl_ground"].includes(anim));
    drawScenePropsLayer(ctx, spec, "fg", effT, W, H, camDxNorm, requestRedraw);
    drawForegroundOcclusion(ctx, spec, effT, W, H, sx, sy, sScale);
    if (sTheme === "pitch_black_void" || storyFx.includes("spotlight_darkness")) {
      const spX = ax + Math.sin(effT * 5.2) * 14 * sW;
      const spY = sy * H - 85 * sScalePx;
      const gSp = ctx.createRadialGradient(spX, spY, 135 * sScalePx, spX, spY, 320 * sScalePx);
      gSp.addColorStop(0, "rgba(4,6,14,0)");
      gSp.addColorStop(0.55, "rgba(8,12,26,0.48)");
      gSp.addColorStop(1, "rgba(3,5,12,0.88)");
      ctx.fillStyle = gSp;
      ctx.fillRect(0, 0, W, H);
    }
    drawVisualCallout(ctx, spec, effT, W, H, sx, sy, sScale);
    ctx.restore();

    // Stage 3: Lens FX (Radial Burst, RGB Glitch, Cinema Bars, Impact Flash, Vignette, Iris)
    let effFx = camFx;
    if (effFx === "auto") {
      if (shotType === "dutch_zoom" || camMotion === "face_snap_zoom") effFx = "radial_burst";
      else if (camMotion === "freeze_punch") effFx = "vignette_focus";
      else effFx = "none";
    }
    if (effFx === "radial_burst" || shotType === "dutch_zoom" || isSnapMoment) {
      ctx.fillStyle = isSnapMoment ? "rgba(255,255,255,0.65)" : "rgba(255,255,255,0.48)";
      for (let i = 0; i < 16; i++) {
        const ang = (i / 16) * Math.PI * 2 + (Math.floor(localT * 14) % 2 === 0 ? 0.06 : 0);
        const rIn = (450 + (i % 3) * 55) * (W / 1080.0);
        const rOut = 1150 * (W / 1080.0);
        ctx.beginPath();
        ctx.moveTo(W / 2 + Math.cos(ang) * rIn, H / 2 + Math.sin(ang) * rIn);
        ctx.lineTo(W / 2 + Math.cos(ang + 0.016) * rOut, H / 2 + Math.sin(ang + 0.016) * rOut);
        ctx.lineTo(W / 2 + Math.cos(ang - 0.016) * rOut, H / 2 + Math.sin(ang - 0.016) * rOut);
        ctx.closePath();
        ctx.fill();
      }
    }
    if (effFx === "cinema_bars") {
      const barH = Math.round(H * 0.09 * easeOutCubic(clamp(localT / 0.30, 0, 1)));
      ctx.fillStyle = "#06070b";
      ctx.fillRect(0, 0, W, barH);
      ctx.fillRect(0, H - barH, W, barH);
    }
    if (effFx === "vignette_focus") {
      const g = ctx.createRadialGradient(W / 2, H / 2, W * 0.25, W / 2, H / 2, H * 0.65);
      g.addColorStop(0, "rgba(0,0,0,0)");
      g.addColorStop(1, "rgba(5,7,14,0.52)");
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, W, H);
    }
    if ((effFx === "impact_flash" && localT < 0.16) || flashTrAlpha > 0.02) {
      const al = Math.max(flashTrAlpha, effFx === "impact_flash" && localT < 0.16 ? (1 - localT / 0.16) * 0.72 : 0);
      ctx.fillStyle = `rgba(255,255,255,${al.toFixed(2)})`;
      ctx.fillRect(0, 0, W, H);
    }
    if (irisFrac !== null) {
      ctx.save();
      ctx.beginPath();
      ctx.rect(0, 0, W, H);
      const r = Math.max(8, Math.hypot(W / 2, H / 2) * irisFrac);
      ctx.arc(W / 2, H / 2, r, 0, Math.PI * 2, true);
      ctx.fillStyle = "#06070b";
      ctx.fill();
      ctx.restore();
    }

    ctx.restore();
  }

  // ── 4. SINGLE GLOBAL rAF SCHEDULER + INTERSECTION CULLING ─────────────────
  const registry = new Map();
  let rafId = null;
  let io = null;

  function ensureObserver() {
    if (io || typeof IntersectionObserver === "undefined") return;
    io = new IntersectionObserver(
      (entries) => {
        entries.forEach((ent) => {
          const item = registry.get(ent.target);
          if (item) item.visible = ent.isIntersecting;
        });
      },
      { threshold: 0.02 }
    );
  }

  let lastTickMs = 0;

  function tick(nowMs) {
    if (nowMs - lastTickMs < 30) {
      rafId = global.requestAnimationFrame(tick);
      return;
    }
    lastTickMs = nowMs;
    const zoom = typeof global.__STICKMAN_ZOOM__ === "number" ? global.__STICKMAN_ZOOM__ : 1.0;
    const zoomCulled = zoom < 0.45;
    let hasActive = false;

    registry.forEach((item, canvas) => {
      if (!canvas.isConnected) {
        if (io) io.unobserve(canvas);
        registry.delete(canvas);
        return;
      }
      if (!item.visible && !item.dirty) return;
      const spec = item.getSpec();
      if (!spec) return;

      const shouldAnimate = !zoomCulled && item.visible && spec.playing;
      if (shouldAnimate) {
        hasActive = true;
        if (item.startMs == null) item.startMs = nowMs - item.restT * 1000;
        const t = (nowMs - item.startMs) / 1000.0;
        item.lastT = t;
        renderFrame(canvas, spec, t, () => renderOnce(canvas));
      } else if (item.dirty) {
        item.startMs = null;
        renderFrame(canvas, spec, item.restT, () => renderOnce(canvas));
        item.dirty = false;
      }
    });

    if (hasActive) {
      rafId = global.requestAnimationFrame(tick);
    } else {
      rafId = null;
    }
  }

  function ensureRunning() {
    if (rafId == null) {
      rafId = global.requestAnimationFrame(tick);
    }
  }

  function renderOnce(canvas) {
    const item = registry.get(canvas);
    if (!item) return;
    item.dirty = true;
    ensureRunning();
  }

  function register(canvas, getSpec, restT = 0.7) {
    if (!canvas) return;
    ensureObserver();
    const existing = registry.get(canvas);
    if (existing) {
      existing.getSpec = getSpec;
      existing.restT = restT;
      existing.dirty = true;
      ensureRunning();
      return;
    }
    const item = {
      getSpec,
      restT,
      lastT: restT,
      startMs: null,
      visible: true,
      dirty: true,
    };
    registry.set(canvas, item);
    if (io) io.observe(canvas);
    renderFrame(canvas, getSpec(), restT, () => renderOnce(canvas));
    ensureRunning();
  }

  function pokeAll() {
    registry.forEach((item) => {
      item.dirty = true;
    });
    ensureRunning();
  }

  function clearAll() {
    registry.forEach((_, canvas) => {
      if (io) io.unobserve(canvas);
    });
    registry.clear();
  }

  // Replay affordance for the node-03 actor preview: reset the clock so the
  // one-shot animation plays again from t=0 (the preview loops one-shots via
  // t % cycle, so Play doubles as Replay).
  function restart(canvas) {
    const item = registry.get(canvas);
    if (!item) return;
    item.startMs = null;
    item.restT = 0;
    item.dirty = true;
    ensureRunning();
  }

  function replayActor() {
    registry.forEach((item) => {
      let spec = null;
      try { spec = item.getSpec(); } catch (e) { spec = null; }
      if (spec && spec.mode === "actor_stage") {
        item.startMs = null;
        item.restT = 0;
        item.dirty = true;
      }
    });
    ensureRunning();
  }

  global.StickmanPreview = {
    ANIM_PRESETS,
    ANIM_CYCLE_SECONDS,
    WORLD_THEMES,
    computePose,
    computeVerbPose,
    resolveVerb,
    directorVerbKeyframes,
    directorGestureKeyframes,
    directorActionPoseFamily,
    classifyActionFamily,
    driverForCanonicalVerb,
    resolveSpecActionPreset,
    resolveEffectiveAnim,
    buildVerbContext,
    specCharacterAction,
    applyDriverPose,
    sampleGestureKeyframes,
    sampleWeightKnots,
    clampFeetToGround,
    clampPose,
    footLocalYs,
    plantedLine,
    jsPoseToPyPose,
    pyPoseToJsPose,
    VERB_RESOLUTION,
    VERB_GAPS,
    GESTURE_KEYFRAMES,
    BLEND_KEYFRAMES,
    GOLDEN_FLIGHT_KEYFRAMES,
    BLEND_PRESET,
    GENERIC_POSE_ANIMS,
    SPEC_ACTION_TO_ANIM,
    resolveHeroActorAdjustment,
    resetSolverHysteresis,
    register,
    pokeAll,
    clearAll,
    restart,
    replayActor,
    renderOnce,
    renderFrame,
  };
})(window);
