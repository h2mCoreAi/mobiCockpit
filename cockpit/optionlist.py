"""The owner's chosen list of game options (2026-12-21): the only ones the Options tab shows for now. The wording is the game's own menu wording.

One line per option: `Menu label | AttributeName | spec | optional note`, `# Group title` lines, and `@ tab` lines (game, comms) that say which Options sub-tab the lines below belong to.
  spec  t            Yes / No switch (stored 1 / 0)
        t:Off,On     a switch with its own two words (stored 0 / 1)
        c:A/B/C      a drop-down; the stored number is the position in the list (0, 1, 2)
        s:lo-hi/step slider; `*k` after the step shows stored x k (a menu 0-100 over a stored 0-1 is `*100`)
        c:Name=2/Other=1   a drop-down whose stored numbers are given (an option where the game does not number its choices 0, 1, 2)
  note  kept for the record where the owner's list and the player's file disagreed when this list was made; it is not shown and never blocks a change.
Nothing here touches a file: cockpit/gamesettings.py attaches these rules to the rows, cockpit/optionedit.py enforces them on every change.
"""

SOURCE = """
@ game
# Game settings
Cinematic Cameras | EnableCinematicCamera | t
Vibration | Vibration | t | Owner confirmed 2026-12-21: the file (No) was right.
Camera Spring Movement | CameraSpringMovement | t
Show Hints | ShowHints | t
Control Hints | ControlHintsEnabled | t
Subtitles Enabled | SubtitlesEnabled | t
Contextual Dialog Subtitles | ContextualDialogSubtitles | t
Cockpit Audio Subtitles | CockpitAudioSubtitles | t
Ship Entry Labels Enabled | ShipEntryLabelsEnabled | t
Law - Report Crime Automatically if Notification is Ignored | ReportCrimeIfIgnoring | t
Text Input Repeat Delay | TextInputRepeatDelay | s:0.1-5.0/0.1
Text Input Repeat Rate | TextInputRepeatRate | s:0-100/1
# On foot and interaction
Sprint Toggle | SprintToggle | t
Crouch Toggle | CrouchToggle | t
Prone Toggle | ProneToggle | t | Your list calls it "Print Toggle"; I took it to be Prone.
Aim Down Sights Toggle | HoldToggleZoom | t | Matched by its value (No); the game calls it Hold Toggle Zoom.
Interaction Mode Toggle | InteractionToggle | t
Interaction Prompt: Display Input Icon | InputPromptDisplayInputIcon | t
Highlighting Mode | InteractionHighlightMode | c:Interaction Mode=2/Always=1 | Menu order confirmed by the owner; the file stores 2 for Interaction Mode. Always = 1 is a guess.
Lean Toggle | LeanToggle | t
Crosshair Mode | CrosshairMode | t:Always Off,Always On
Crosshair Opacity | CrosshairOpacity | s:0-100/1*100
Hitmarker enabled | HitmarkerMode | t
Weapon Mount - Use FPS-Style Mouse Rotation (instead of Turret) | WeaponMountUseFPSRotation | t
Star Map Zoom Speed | StarMapZoomSpeed | s:0-100/1*10 | Your list says 30; your file stores 3, so I show it times 10.
# Flight defaults
Power-Draw missing power from other pools when assigning | Engineering_AutomaticPowerDistributionEnabled | t
Defaults - Flight - Automatic Slowdown On | IFCS_Setting_AutoPrecisionModeEnabled | t
Defaults - Flight - Decoupled On | IFCS_Setting_CoupledEnabled | t | The game stores this under "coupled"; your file says 1 and your list says Yes, so 1 is taken as Yes.
Defaults - Flight - ESP On | IFCS_Setting_EspEnabled | t
Defaults - Flight - Wind Compensation On | IFCS_Setting_WindCompensationEnabled | t
Defaults - Flight - G-Safe On | IFCS_Setting_GSafeEnabled | t
Defaults - Flight - Boost Disables G-Safe | IFCS_Setting_GSafeDisabledByBoost | t
Defaults - Flight - Cruise Mode On | IFCS_Setting_StickyThrottleEnabled | t
Defaults - Flight - Space Brake Enables Boost | IFCS_Setting_SpacebrakeEnablesBoost | t
Defaults - Flight - Speed Limiter On | IFCS_Setting_SpeedLimiterOn | t
Defaults - Flight - Proximity Assist On | IFCS_Setting_ProximityAssistEnabled | t
Defaults - HUD - Advanced HUD on in SCM | FlightController_Setting_AdvancedHudScmEnabled | t
Defaults - HUD - Advanced HUD on in Nav | FlightController_Setting_AdvancedHudNavEnabled | t
Defaults - HUD - Advanced HUD Prefers Labels | FlightController_Setting_AdvancedHudLabelsEnabled | t
Defaults - HUD - Course Prediction On | FlightController_Setting_CoursePredictionEnabled | t
Defaults - Light Amplification Enabled | FlightController_Setting_LightAmplificationEnabled | t
Defaults - Lights - Enabled | LightGroupController_Setting_LightsEnabled | t
Flight - HOTAS Thrust Invert Toggle | FlightThrustInvertToggle | t
Pilot - Relative Throttle - Axis Crossing Trap Time (sec) | FlightRelativeThrottleTrapTime | s:0.1-1.0/0.1
Pilot - Relative Throttle - Axis Crossing Trap Threshold | FlightRelativeThrottleTrapThreshold | s:0-100/1*200 | Owner: the in-game slider is 0-100 and shows 40 for the stored 0.2, so the scale is x200.
Pilot - ESP - Assist Strength | PilotEspStrength | s:0.1-1.0/0.01
Pilot - ESP - Dampening Amount | PilotEspDampening_DEPRECATED | s:0.1-1.0/0.01 | Owner confirmed: 0.4 is right.
# Virtual joystick and mouse
VJoy - Visibility | VJoyVisibility | c:Disabled/Visible only with mouse input/Always visible
VJoy - Show deadzone for mouse | VJoyShowDeadzone | t
VJoy - Pilots - Range (degrees) | VJoyAnglePilots | s:4.0-25.0/0.1
VJoy - Pilots - Use Raw Input | VJoyUseRawInput | t
Pilot - VJoy - Mouse Deadzone (% of the range) | VJoyCombinedDeadZone | s:0-20/0.01
Pilot - Velocity Indicator | VelocityIndicatorDisplayType | c:Always Off/Fading/Always On
VJoy - Drivers - Range (degrees) | VJoyMgvAngle | s:0-25/0.01 | Owner confirmed: the file (19.5) is right.
Driver - VJoy - Mouse Deadzone (% of the range) | VJoyMgvCombinedDeadZone | s:0-20/0.01 | Owner: no change needed, the file is right.
VJoy - Turret Gunners - Range (degrees) | VJoyTurretAngle | s:4-25/0.01
Turrets - VJoy - Mouse Deadzone (% of range) | VJoyTurretCombinedDeadZone | s:0-20/0.01
# Turrets, salvage and tractor beam
Turret E.S.P. - Enabled by default | TurretsEspDefaultOn | t
Turret E.S.P. - Strength | TurretsEspStrength | s:0-1/0.01
Turret E.S.P. - Dampening Curvature | TurretsEspDampening | s:0-1/0.01
Turret - Mouse - Move Mode | TurretDefaultMouseMode | c:VJoy Dragging/Relative Mouse Dragging/Pointer
Turret - Mouse - Adaptive Sensitivity (except VJoy) | TurretRelativeMouseModeAdaptiveZoomSensitivity | t
Salvage - Mouse Input - Lock vehicle rotation when using free gimbal | SalvageFreeGimbalLocksRotation | t
Salvage - Aim Nudge Sensitivity | SalvageAimNudgeSensitivity | s:0-100/0.01
Tractor Beam - when rotating use rotated object space instead of player space | TractorBeamRotationMode | t
# Weapons
Defaults - Weapons - Default Convergence Distance | Weapon_Setting_FallbackConvergenceDistance | s:50-8000/1
Turret - Light Amplification Enabled | Turret_Setting_LightAmplificationEnabled | t
Defaults - Weapons (Pilot) - Gimbals Locked | Weapon_Setting_Gimbals_Locked_Pilot | t
Defaults - Weapons (Gunner) - Gimbals Locked | Weapon_Setting_Gimbals_Locked_Gunner | t
Defaults - Weapons (Driver) - Gimbals Locked | Weapon_Setting_Gimbals_Locked_Driver | t
Defaults - Weapons - Magnified UI On | Weapon_Setting_Magnified_UI | t
Defaults - Weapons - Precision Lines On | Weapon_Setting_Precision_Lines | t
Defaults - Weapons - Staggered Fire On | Weapon_Setting_Staggered_Firing | t
Defaults - Weapons - Lag Pips On | Weapon_Setting_Lag_Pips | t
Defaults - Weapons - Use Individual Pips | Weapon_Setting_Single_Pips | t
Defaults - Weapons - Fading Pips On | Weapon_Setting_Fading_Pips | t
Pilot - Weapons - Manual Gimbal Mode - Default Slaving | ManualGimbalModeShipsDefault | c:Use VJoy/Use Look Direction
Pilot - Weapons - Manual Gimbal Mode - Freelook Slaving | ManualGimbalModeShipsFreeLook | c:Same as Default/Force Using VJoy/Force Using Look Direction
Driver - Weapons - Manual Gimbal Mode - Default Slaving | ManualGimbalModeMgvDefault | c:Use VJoy/Use Look Direction
Driver - Weapons - Manual Gimbal Mode - Freelook Slaving | ManualGimbalModeMgvFreeLook | c:Same as Default/Force Using VJoy/Force Using Look Direction
Turret - Weapons - Manual Gimbals - Default Target | ManualGimbalModeTurretsDefault | c:Use VJoy/Use Look Direction
Turret - Weapons - Manual Gimbals - Freelook Target | ManualGimbalModeTurretsFreeLook | c:Same as Default/Force Using VJoy/Force Using Look Direction
Missiles - Armed Missile Count Can Loop | MissilesIncreaseCountLoop | t:Yes,No | Owner: the game shows No / Yes and No is selected while the file stores 1, so the stored number is inverted.
Bombs - Desired Impact Point Direction | BombsDesiredImpactPointDirection | c:Fixed Aim direction always/Look Direction always/Look Direction only in free look | Menu order confirmed by the owner; the file stores 0 (Fixed Aim Direction Always).
# Targeting
Vehicles - Targeting - Locked - Show Heading | TargetingShowHeading | t
Vehicles - Targeting - Locked - Show Distance | TargetingShowDistance | t
Vehicles - Targeting - Locked - Show Name | TargetingShowName | t
Vehicles - Targeting - Show Reticle | ShowSelectedTargetReticle | t
Vehicles - Targeting - Target Direction | TargetSelectionDirectionSource | c:Aim crosshair/View direction/Forward direction
Vehicles - Targeting - Target Arrow Display Mode | TargetingArrowDisplayMode | c:Based on HUD/Based on Head/Based on HUD and Head
Vehicles - Targeting - Pinning - Overflow Behavior | TargetingPinnedOverflowBehaviour | t:Overflow disabled,Overflow enabled
Vehicles - Targeting - Enable Auto Zoom On Locked Target | AutoZoomOnSelectedTarget | t
Vehicles - Targeting - Max Auto Zoom Level | AutoZoomOnSelectedTargetStrength | s:0-100/1*100
# Look ahead
Pilot - Look Ahead - Enabled | LookAheadEnabledSpaceship | t
Pilot - Look Ahead - Strength - VJoy | LookAheadStrengthVJoy | s:0-1/0.01
Pilot - Look Ahead - Strength - Forward Vector | LookAheadStrengthForward | s:0-1/0.01
Pilot - Look Ahead - Strength - Velocity Vector | LookAheadStrengthVelocityVector | s:0-1/0.01
Pilot - Look Ahead - Strength - Look Into Turns | LookAheadStrengthYawPitch | s:0-1/0.01
Pilot - Look Ahead - Strength - Roll Into Turns | LookAheadStrengthRoll | s:0-1/0.01
Pilot - Look Ahead - Strength - Jump Point Tunnel | LookAheadStrengthJumpPointSpline | s:0-1/0.01
Pilot - Look Ahead - Strength - Horizon | LookAheadStrengthHorizonLookAt | s:0-1/0.01
Pilot - Look Ahead - Strength - Horizon Head Alignment | LookAheadStrengthHorizonAlignment | s:0-1/0.01
Pilot - Look Ahead - Strength - Look At Target | LookAheadStrengthTargetSoft | s:0-1/0.01
Pilot - Look Ahead - Strength - Quantum Boost Target | LookAheadStrengthQuantumBoostTarget | s:0-1/0.01
Turret - Look Ahead - Enabled | LookAheadEnabledTurret | t
Turret - Look Ahead - Strength - Forward Vector | LookAheadStrengthTurretForward | s:0-1/0.01
Turret - Look Ahead - Strength - Target Tracking | LookAheadStrengthTurretTargetSoft | s:0-1/0.01
Turret - Look Ahead - Strength - VJoy | LookAheadStrengthTurretVJoy | s:0-1/0.01
Turret - Look Ahead - Strength - Look Into Turns | LookAheadStrengthTurretPitchYaw | s:0-1/0.01
Driver - Look Ahead - Enabled | LookAheadEnabledMGV | t
Driver - Look Ahead - Strength - Target Tracking | LookAheadStrengthMgvTargetSoft | s:0-1/0.01
Driver - Look Ahead - Strength - VJoy | LookAheadStrengthMgvVJoy | s:0-1/0.01
Driver - Look Ahead - Strength - Look Into Turns | LookAheadStrengthMgvPitchYaw | s:0-1/0.01
Driver - Look Ahead - Strength - Horizon Alignment | LookAheadStrengthMgvHorizonAlignment | s:0-1/0.01
Driver - Look Ahead - Strength - Forward | LookAheadStrengthMgvForward | s:0-1/0.01 | Your list line was cut off after "strength"; I took it to be Forward, the one Driver option left.
Pilot / Driver / Turret - Automatically Enable Target Padlock | LookAheadAutoTargetPadlockEnabled | t
# Camera and vehicles
G-force induced head movement | GForceHeadBobScale | s:0-1/0.01
G-force induced afterburner zoom | GForceBoostZoomScale | s:0-1/0.01
Global camera shake | ShakeScale | s:0-1/0.01
Vehicle weapon recoil scale | VehicleWeaponRecoilScale | s:0-1/0.01
Vehicles - Exiting Combat Seats Requires Hold (250ms) | VehicleSeatExitNeedsHold | t
# Nameplates, social and radar
Show party nameplate | ShowPartyNameplate | t
Party nameplate distance | PartyNameplateDistance | s:0-100000/1
Show friendly contact nameplate | ShowContactFriendlyNameplate | t
Show neutral/hostile contact nameplate | ShowContactNeutralHostileNameplate | t | Owner: no change needed, the file is right.
Show contact distance | ShowContactDistance | t
Social - friend requests | FriendRequests | t:Disabled,Enabled
Social - friend request notifications | FriendRequestsNotifications | t:Disabled,Enabled
Social - party invite notifications | RestrictPartyInvitesNotifications | t:From Anyone,Friends Only
Social - currency transfer notifications | RestrictCurrencyTransferNotifications | t:From Anyone,Friends Only
Social - comms calls notifications | RestrictCommsCallsNotifications | t:From Anyone,Friends Only
Emissions HUD - display signature values | ShowEmissionsText | t
Lock ping controls to scanning mode | LockVehiclePingToScanMode | t
Show scan wave highlights on vehicle contacts | ShowScanWaveHighlightsVehicle | t
Show scan wave highlights on FPS contacts | ShowScanWaveHighlightsFPS | t
@ comms
# Microphone and voice
Mute microphone | MuteMicrophoneVoIP | t
Microphone volume | MicrophoneVolume | s:0-100/1
VOIP audio volume | AudioVOIPVolume | s:0-100/1*100
Enable level-activated voice transmission | EnableLevelActivatedVoiceTransmission | t
Voice level on threshold (dB) | VoiceLevelOnThreshold | s:-96-0/1
# Head tracking - general
Head tracking - General - Source | HeadtrackingSource | c:Disabled - no source=0/TrackIR or Faceware (FOIP must be enabled)=1/Tobii=3/HMD=2 | Your file stores 3 for Tobii (confirmed). The numbers for TrackIR / Faceware (1) and HMD (2) are a guess.
Head tracking - General - Toggle - Enabled | HeadtrackingToggle | t
Head tracking - General - Use position offsets in cockpits | HeadtrackingEnableSeatPositionOffset | t
Head tracking - General - Toggle - Auto Recalibrate | HeadtrackingToggleAutoCalibrate | t
Head tracking - General - Global Smoothing - Position | HeadtrackingGlobalSmoothingPosition | s:0-100/1
Head tracking - General - Global Smoothing - Rotation | HeadtrackingGlobalSmoothingRotation | s:0-100/1
Head tracking - General - Toggle - Disable while seated | HeadtrackingDisableDuringSeat | t
Head tracking - General - Toggle - Disable during interaction mode | HeadtrackingDisableDuringIM | t
Head tracking - General - Toggle - Disable during FPS | HeadtrackingDisableDuringWalking | t
Head tracking - General - Disable during ADS | HeadtrackingDisableDuringADS | t
Head tracking - General - Toggle - Disable during MobiGlas | HeadtrackingDisableDuringMobiGlas | t
Head tracking - General - Toggle - Disable during precision target | HeadtrackingDisableDuringVehicleAds | t
Head tracking - General - Enable roll in seats | HeadtrackingEnableRollSeat | t
Head tracking - General - Enable roll in FPS | HeadtrackingEnableRollFPS | t
Head tracking - General - External view toggle enabled | HeadtrackingThirdPersonCameraToggle | t
Head tracking - General - External view - Disabled in inventory | HeadtrackingThirdPersonDisableDuringInventory | t
Head tracking - General - Hold - Use device offset | HeadtrackingHoldUseRawDuringHold | t
Head tracking - General - Disable after x seconds of missing input | HeadtrackingInactivityTime | s:0.1-10/0.01
# Head tracking - Tobii (general)
Head tracking - Tobii - Position - Input scale | TobiiHeadPositionScale | s:1-10/0.01
Head tracking - Tobii - Position - Dead zone left/right | TobiiHeadPositionDeadZoneX | s:0-1/0.01
Head tracking - Tobii - Position - Dead zone forward/back | TobiiHeadPositionDeadZoneY | s:0-1/0.01
Head tracking - Tobii - Position - Dead zone up/down | TobiiHeadPositionDeadZoneZ | s:0-1/0.01
Head tracking - Tobii - Position offset based on rotation | TobiiCouplePositionOffsetToOrientation | t
Head tracking - Tobii - Gaze based target selection | TobiiGazeBasedTargetSelection | t
Head tracking - Tobii - Gaze based missile lock | TobiiGazeBasedMissileLock | t
Head tracking - Tobii - Gaze based desired impact point | TobiiGazeBasedBombDesiredImpactPoint | t
# Head tracking - Tobii (seated)
Head tracking - Tobii - Seat - Input gaze method | TobiiGazeInputMethod_Profile0 | c:Camera boost (disables Input Mix)/Input Mix (disables Camera boost)
Head tracking - Tobii - Seat - Camera boost value | TobiiCameraBoostValue_Profile0 | s:0-2/0.01
Head tracking - Tobii - Camera boost deadzone | TobiiCameraBoostGazeDeadzone_Profile0 | s:0-1/0.01
Head tracking - Tobii - Seated - Input mix (0: Gaze, 1: Head) | TobiiInputMixEyeHeadTrackingRatio_Profile0 | s:0-1/0.01
Head tracking - Tobii - Seated - Gaze responsiveness | TobiiInputMixGazeResponsiveness_Profile0 | s:0-1/0.01
Head tracking - Tobii - Seated - Head sensitivity yaw | TobiiHeadSensitivityYaw_Profile0 | s:0-5/0.01
Head tracking - Tobii - Seated - Head sensitivity pitch | TobiiHeadSensitivityPitch_Profile0 | s:0-5/0.01
Head tracking - Tobii - Seated - Head sensitivity roll | TobiiHeadSensitivityRoll_Profile0 | s:0-5/0.01
Head tracking - Tobii - Seated - Center stabilization | TobiiHeadCenterStabilization_Profile0 | s:0-1/0.01
Head tracking - Tobii - Seated - Auto center enabled | TobiiHeadViewAutoCenter_Profile0 | t
# Head tracking - Tobii (on foot)
Head tracking - Tobii - FPS - Input gaze method | TobiiGazeInputMethod_Profile1 | c:Camera boost (disables Input Mix)/Input Mix (disables Camera boost)
Head tracking - Tobii - FPS - Camera boost value | TobiiCameraBoostValue_Profile1 | s:0-2/0.01
Head tracking - Tobii - FPS - Camera boost deadzone | TobiiCameraBoostGazeDeadzone_Profile1 | s:0-1/0.01
Head tracking - Tobii - FPS - Input mix (0: Gaze, 1: Head) | TobiiInputMixEyeHeadTrackingRatio_Profile1 | s:0-1/0.01
Head tracking - Tobii - FPS - Gaze responsiveness | TobiiInputMixGazeResponsiveness_Profile1 | s:0-1/0.01 | Your list says 0.50; your file stores 0.75.
Head tracking - Tobii - FPS - Head sensitivity yaw | TobiiHeadSensitivityYaw_Profile1 | s:0-5/0.01
Head tracking - Tobii - FPS - Head sensitivity pitch | TobiiHeadSensitivityPitch_Profile1 | s:0-5/0.01
Head tracking - Tobii - FPS - Head sensitivity roll | TobiiHeadSensitivityRoll_Profile1 | s:0-5/0.01
Head tracking - Tobii - FPS - Center stabilization | TobiiHeadCenterStabilization_Profile1 | s:0-1/0.01
Head tracking - Tobii - FPS - Auto center enabled | TobiiHeadViewAutoCenter_Profile1 | t
# Faceware
Faceware - Camera rotation | FoIPCameraRotation | c:No rotation/90 degrees/180 degrees/270 degrees
Faceware - Enable FOIP (facial tracking) | EnableFacewareSystemLive | t | Your file stores -1 (the game's default); your list says Yes. Shown as (-1) until you pick Yes or No.
Head tracking - Faceware - Sensitivity - Pitch | HeadTrackingFacewarePitchMultiplier | s:0-15/0.01
Head tracking - Faceware - Sensitivity - Yaw | HeadTrackingFacewareYawMultiplier | s:0-15/0.01
Head tracking - Faceware - Sensitivity - Roll | HeadTrackingFacewareRollMultiplier | s:0-15/0.01
Head tracking - Faceware - Tracking threshold (degrees) | HeadTrackingFaceWareDeadzoneOffset | s:0-10/0.01
Head tracking - Faceware - Dead zone - Yaw | HeadTrackingFaceWareDeadzoneRotationYaw | s:0-179/0.1 | Your list says 25.1; your file stores 10.
Head tracking - Faceware - Deadzone - Pitch | HeadTrackingFaceWareDeadzoneRotationPitch | s:0-89/0.1
Head tracking - Faceware - Deadzone - Roll | HeadTrackingFaceWareDeadzoneRotationRoll | s:0-89/0.1
Head tracking - Faceware - Smoothing speed | HeadTrackingFaceWareSmoothing | s:0.01-1/0.01 | Your list says 1.00; your file stores 0.05. The menu may use a different scale.
Head tracking - Faceware - Position - Input scale | HeadTrackingFaceWarePositionScale | s:0-100/1 | Your list says 11; your file stores 0.03. The menu may use a different scale.
Head tracking - Faceware - Position - Dead zone left/right | HeadTrackingFaceWarePositionDeadZoneLeftRight | s:0-1/0.01
Head tracking - Faceware - Position - Dead zone up/down | HeadTrackingFaceWarePositionDeadZoneUpDown | s:0-1/0.01
Head tracking - Faceware - Position - Dead zone forward/back | HeadTrackingFaceWarePositionDeadZoneForwardBack | s:0-1/0.01
Head tracking - Faceware - Position offset based on rotation | HeadTrackingFaceWareCouplePositionOffsetToOrientation | t
# Services and telemetry
Local services access | LocalServicesExternal | c:Local only/External
Game telemetry | GameTelemetryEnabled | t | mobiCockpit needs this on.
Game telemetry debug info | GameTelemetryDebugInfo | t
"""


import re  # noqa: E402


def _num(text):
    f = float(text)
    return int(f) if f == int(f) and "." not in text else f


def parse(source=SOURCE):
    """[{name, label, group, order, kind, ...}] in the owner's order. kind: toggle (labels [off, on]), choice (labels), slider (min, max, step, scale)."""
    out, group, tab = [], "", "game"
    for line in source.strip().splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("@"):
            tab = line[1:].strip()
            continue
        if line.startswith("#"):
            group = line[1:].strip()
            continue
        parts = [p.strip() for p in line.split("|")]
        label, name, spec = parts[0], parts[1], parts[2]
        e = {"name": name, "label": label, "group": group, "tab": tab, "order": len(out), "note": parts[3] if len(parts) > 3 else ""}
        if spec == "t":
            e.update(kind="toggle", labels=["No", "Yes"])
        elif spec.startswith("t:"):
            e.update(kind="toggle", labels=spec[2:].split(","))
        elif spec.startswith("c:"):
            items = spec[2:].split("/")
            names = [i.rpartition("=")[0] if "=" in i else i for i in items]
            vals = [int(i.rpartition("=")[2]) if "=" in i else n for n, i in enumerate(items)]
            e.update(kind="choice", labels=names, values=vals)
        elif spec.startswith("s:"):
            rng, _, rest = spec[2:].partition("/")
            m = re.match(r"^(-?[\d.]+)-(-?[\d.]+)$", rng)
            lo, hi = m.group(1), m.group(2)
            step, _, scale = rest.partition("*")
            e.update(kind="slider", min=_num(lo), max=_num(hi), step=float(step), scale=float(scale) if scale else 1.0)
        else:
            raise ValueError("bad spec for %s: %s" % (name, spec))
        out.append(e)
    return out


LIST = parse()
BY_NAME = {e["name"]: e for e in LIST}


def check(entry, value):
    """"" when `value` (text, as stored in the file) is allowed for this option, else the reason. The only validation that knows real ranges."""
    try:
        f = float(value)
    except (TypeError, ValueError):
        return "That option takes a number."
    if f != f or f in (float("inf"), float("-inf")):
        return "That option takes a number."
    k = entry["kind"]
    if k == "toggle":
        return "" if f in (0.0, 1.0) and value.strip() in ("0", "1") else "That option is an on/off switch (0 or 1)."
    if k == "choice":
        return "" if f == int(f) and int(f) in entry["values"] and "." not in value else "Pick one of the %d choices." % len(entry["labels"])
    shown = f * entry["scale"]
    eps = entry["step"] / 1000.0
    if shown < entry["min"] - eps or shown > entry["max"] + eps:
        return "The game's menu allows %s to %s." % (entry["min"], entry["max"])
    return ""
