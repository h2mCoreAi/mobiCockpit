# Русский игровой глоссарий mobiCockpit

Сверка выполнена 24.12.2026 для интерфейса mobiCockpit 0.7.5. Проверялись термины
систем корабля, полёта, ресурсов, торговли, индустрии, повреждений и навигации.

## Источники и границы

- **Английский оригинал:** установленный LIVE,
  `D:\StarCitizen\LIVE\data\Localization\english\global.ini` — 94 919 записей `key=value`.
- **Русский из `global.ini`:** перевод сообщества VERSiKit из
  `C:\!Projects\StarCitizenLocalServer_Cloud\versekit-ru\ru-updates\local-ru-dev.4-20261219-145039\data-before\global.ini`
  — 94 907 записей; все его ключи есть в английском файле. Это **не официальная**
  русская локализация CIG: официального русского файла в установленной игре нет.
- Значения ниже прочитаны из одного и того же ключа `global.ini` в двух файлах.
  Это снимок терминологии на 19.12.2026, а не гарантия будущих обновлений игры.
  Регистр в таблице — как в игре; в приложении используются обычные строчные/заглавные
  формы интерфейса.
- Игровые `global.ini` **не входят в репозиторий и не распространяются** с
  mobiCockpit. Для этих подписей интерфейс читает только собственный
  `cockpit/locales/ru.json`; рантайм-зависимости от `global.ini` нет. В документе
  приведены лишь отдельные термины и ключи, без копирования игровых текстов.

Просмотрены все **1 270** ключей `cockpit/locales/ru.json`; `en.json`, ключи и
плейсхолдеры не менялись. В `cockpit/static/index.html` русских игровых подписей
нет (только нативные названия языков), файла `app.html` в репозитории нет.

## Исправленные расхождения

В таблице — русский из `global.ini` → что применено в приложении (было → стало).

| English game term | Русский из `global.ini` (VERSiKit) и ключ | Применённые строки приложения |
|---|---|---|
| Boost | `УСКОРЕНИЕ` — `hud_Label_TurboMode_Boost` (`BOOST`) | `fv.boost`: Форсаж → Ускорение; `misc.boost`: Форсаж {value}% → Ускорение {value}%; `mfd.boost_output`: Мощность форсажа → Мощность ускорения; `help.tab.flight`: форсаж → ускорение |
| G-load / G-force | `ПРЕДЕЛЬНАЯ ПЕРЕГРУЗКА` — `hud_GForceWarning` (`G-FORCE WARNING`) | `fv.fuel_load`: Топливо и нагрузка → Топливо и перегрузка; `help.tab.flight`: «Топливо и нагрузка» → «Топливо и перегрузка» |
| Shields down | `ЩИТЫ СБИТЫ` — `hud_ShieldsDown` | `fv.shields_down`: Щиты на нуле → Щиты сбиты |
| Shields Offline (в приложении: Shields off) | `Щиты отключены` — `Dlg_SC_ac_simulator_shields_offline_2150` | `fv.shields_off`: Щиты выключены → Щиты отключены |
| Quantum Travel | `КВАНТОВОЕ ПЕРЕМЕЩЕНИЕ` — `Hints_Quantum_Travel_Title` | `alerts.title.quantum`: Квантовый полёт → Квантовое перемещение; `alerts.note.quantum`: квантового полёта → квантового перемещения |
| Countermeasures | `КОНТРМЕРЫ (1/2)` — `dfm_ui_Countermeasures_Title` | `fv.countermeasures`, `mfd.title_cm`, `alerts.title.countermeasures`: Ловушки → Контрмеры; `fv.cm_hint`, `fv.cm_launch_hint`, `fv.cm_flash_stop`, `settings.actions_help`, `help.tab.flight`, `hudmgr.ship_combat_desc`, `setup.tap_alerts_more`: ловушки / ловушек / ловушках → контрмеры / контрмер / контрмерах |
| Decoy | `Приманка` — `Dlg_SC_bb_bb_factory_ANVL_weapons_flare_launched_0360` | `alerts.note.countermeasures`: ловушек → приманок |
| Noise | `ШУМЫ` — `hud_countermeasure_smokescreen` | `alerts.note.countermeasures`: помех → шумов |
| Repair, Refuel, Restock | `РЕМОНТ, ЗАПРАВКА, ВОСПОЛНЕНИЕ` — `Hints_CryAstro_Title` | `alerts.note.rrr`: о ремонте, переоснащении и заправке → о ремонте, заправке и восполнении |
| Landing gear up | `Шасси убрано` — `DXSM_SSCV_ARGO_OEM_UI_Landing_Gear_Retracted,P` | `alerts.title.gearup`: Шасси не выпущены → Шасси убрано; `alerts.note.altitude`: а шасси выпущены → а шасси убрано (исправлены смысл и согласование) |
| Coupled | `БЕЗЫНЕРЦИОННЫЙ РЕЖИМ` — `hud_Coupled` | `ifcs.coupled`: Связанный → Безынерционный режим |
| Decoupled | `ИНЕРЦИОННЫЙ РЕЖИМ` — `PIT_Decoupled` | `btn.decoupled`: Расцеплен → Инерционный режим |
| Cruise | `КРУИЗНЫЙ` — `dfm_ui_ifcsCruise` | `ifcs.cruise`: Круиз → Круизный |
| Stability (IFCS) | `Стабилизация` — `ui_v_ifcs_stability_toggle` (`IFCS — Стабилизация — Переключить`), `ui_mfd_config_ifcs_stability` (`ВКЛЮЧИТЬ СТАБИЛИЗАЦИЮ`) | `ifcs.stability` (подпись статуса и кнопки): Стабильность → Стабилизация |
| Proximity Assist | `Ассистент предотвращения столкновений` — `ui_mfd_config_ifcs_proximity_assist` (`ВКЛЮЧИТЬ АССИСТЕНТ ПРЕДОТВРАЩЕНИЯ СТОЛКНОВЕНИЙ`) | `ifcs.prox_assist`: Помощь у препятствий → Ассистент предотвращения столкновений; `btn.proximity`: Близость → Ассистент столкновений (короткая подпись кнопки) |
| Gravity Compensation | `Компенсация гравитации` — `ui_v_ifcs_toggle_gravity_compensation` | `btn.grav_comp`: Компенсация G → Компенсация гравитации (`ifcs.gravity_comp` уже совпадал) |
| Speed Limiter | `ОГРАНИЧИТЕЛЬ СКОРОСТИ` — `ui_mfd_config_ifcs_speed_limiter` | `btn.limiter`: Ограничитель → Ограничитель скорости (`ifcs.speed_limiter` уже совпадал) |
| Advanced HUD | `Расширенный HUD` — `ui_v_flight_advanced_hud_toggle` (`Расширенный HUD — Переключить`) | `btn.adv_hud`: Доп. HUD → Расширенный HUD |
| Flight Ready | `ЗАПУСТИТЬ ВСЕ СИСТЕМЫ` — `ui_interactor_flight_ready` | `btn.flight_ready`: Готов к полёту → Запустить все системы; `help.tab.flight`: FLIGHT READY → «Запустить все системы» |
| Throttle - Cruise Mode | `КРУИЗ-КОНТРОЛЬ — ПЕРЕКЛ.` — `ui_v_ifcs_throttle_swap_mode` | `btn.throttle_mode`: Режим тяги → Круиз-контроль (кнопка вызывает именно переключатель круиз-режима) |
| Lights | `СВЕТ` — `PIT_Lights` | `btn.lights`: Огни → Свет; `help.tab.flight`: «Огни» → «Свет» |
| Guns (operator mode) | `ОРУЖИЕ` — `operatorMode_Combat,P`; HUD: `ОРУДИЯ` — `hud_Guns` | `btn.guns`: Пушки → Оружие |
| Gimbal | `ПОДВЕС` — `hud_GimbalMode` | `btn.gimbals`: Гимбалы → Подвес |
| Gimbals Locked | `ФИКСАЦИЯ ПОДВЕСА` — `ui_mfd_config_gunnery_gimbals_locked` | `mfd.gimbals_locked`: Гимбалы заблокированы → Фиксация подвеса; `misc.default_gimbals`: … Гимбалы заблокированы → … Фиксация подвеса |
| PIP | `PIP` — `hud_aimable_aim_type_short_pip_aiming` | `btn.single_pip`: Одна метка → Один PIP; `btn.pip_fade`: Затухание метки → Затухание PIP |
| PIP Precision Lines | `линии точности PIP` — `ui_v_weapon_pip_prec_line_toggle` (`Переключить отображение линий точности PIP`) | `btn.precision`: Точность → Линии точности PIP |
| Staggered Fire | `Поочерёдный огонь` — `ui_v_weapon_staggered_fire_toggle` (`Поочерёдный огонь — Переключить Вкл./Откл.`) | `btn.stagger`: Разброс → Поочерёдный огонь |
| Lock/Unlock Doors | `Заблокировать/Разблокировать двери (Перекл.)` — `ui_CICockpitLockToggleAll` | `btn.door_locks`: Замки дверей → Блокировка дверей |
| Port Lock All | `Заблокировать все порты` — `ui_PortLockAll`; `Переключить блокировку всех портов` — `ui_PortLockToggleAll` | `btn.port_locks`: Замки люков → Блокировка портов |
| Sensors | `ДАТЧИКИ` — `ui_label_sensors`; `Датчики` — `Dlg_SC_bb_bb_factory_ANVL_systems_sensors_0860` | `power.sensors`: Сенсоры → Датчики |
| Shield Generator | `ГЕНЕРАТОРЫ ЩИТА` — `item_TypeShield`; `Генератор щита` — `item_displayType_ShieldGenerator` | `power.shield_gens`, `power.shield_generators`: Генераторы щитов → Генераторы щита |
| Vehicle / No vehicle / Ground Vehicles | `ТЕХНИКА` — `PIT_ACVehicleSystems`; `НЕТ ТЕХНИКИ` — `item_qt_no_vehicle`; `НАЗЕМНАЯ ТЕХНИКА` — `ea_ui_frontend_filter_GroundVehicles` | `rail.no_vehicle`: Нет транспорта → Нет техники; `rail.not_in_vehicle`: Вы не в транспорте → Вы не в технике; `fv.not_vehicle`: ВНЕ ТРАНСПОРТА → ВНЕ ТЕХНИКИ; `foot.vehicle`, `industry.vehicle`: Транспорт → Техника; `keybinds.cat.ground`: Наземный транспорт → Наземная техника; `help.tab.prospect`: транспорт / наземный транспорт → техника / наземная техника |
| Hauling | `ГРУЗОПЕРЕВОЗКА` — `mobiGlas_ui_MissionType_Hauling` | `nav.haul`: Перевозки → Грузоперевозка; `help.tip.haul`, `help.section.1.item.0.text`: Перевозки → Грузоперевозка / «Грузоперевозку» |
| Salvage | `УТИЛИЗАЦИЯ` — `mobiglas_ui_Salvage`, `operatorMode_Salvage,P` | `keybinds.cat.work`: Добыча, переработка и сканирование → Добыча, утилизация и сканирование |
| Yield (refinery) | `ДОХОД` — `refinery_ui_JobCard_Table_Yield` | `industry.method_yield`: Выход: {value} → Доход: {value} |
| Restricted Area | `ЗАКРЫТАЯ ЗОНА` — `hud_law_RestrictedArea` | `alerts.title.trespass`: Запретная зона → Закрытая зона; `alerts.note.trespass`: в запретной зоне → в закрытой зоне |

В `help.tab.flight` заодно обновлены ссылки на уже переведённые подписи интерфейса:
`Gear`/`Lights` → «Шасси»/«Свет», группы `Power … Seat` → «Питание», «Компьютер»,
«Корабль», «Датчики», «Прицел», «Перемещение», «Кресло», `PILOT` → «Пилот».

## Проверено — уже совпадает, не менялось

| English game term | Русский из `global.ini` (VERSiKit) и ключ | Где в приложении уже так |
|---|---|---|
| Shields | `ЩИТЫ` — `dfm_ui_Shields_Title` | `fv.shields_hull`, `btn.shields`, `power.shield_gens` и др. |
| Hull | `КОРПУС` — `RN_Hull,P` | `fv.hull`, `fv.shields_hull`, `hudmgr.ship_combat_desc` |
| Fuel | `ТОПЛИВО` — `RN_resource_Fuel,P` | `fv.fuel`, `alerts.title.fuel` (водородное топливо) |
| Hydrogen | `ВОДОРОД` — `mobiGlas_ui_shipSatus_Hydrogen` | `fv.hydrogen` |
| Hydrogen Fuel | `ВОДОРОДНОЕ ТОПЛИВО` — `RN_resource_HydrogenFuel,P` | `alerts.title.fuel`, `alerts.note.fuel`, `help.tab.flight` |
| Quantum Fuel | `КВАНТОВОЕ ТОПЛИВО` — `RN_resource_QuantumFuel,P` | `fv.q` показывает краткую игровую форму «Квант» (`dfm_ui_ifcsQuantum`: `КВАНТ`); отдельной длинной подписи в каталоге нет |
| Quantum Drive | `КВАНТОВЫЙ ДВИГАТЕЛЬ` — `Hints_Quantum_Drive_Title` | `btn.quantum_drive` |
| Scan / Scanning | `СКАНИРОВАНИЕ` — `ui_controlhint_scan_quick` | `btn.scan`, `keybinds.cat.work` |
| Mining | `ДОБЫЧА` — `Hints_Mining_Title` | `nav.prospect`, `help.tab.prospect`, `setup.tour.industry` |
| Refinery / Refining | `ПЕРЕРАБОТКА` — `ui_interactor_generic_refinery`, `refueling_ui_Login_Refining` | `nav.refinery`, `alerts.title.refinery`, `help.tab.refinery` |
| Cargo | `ГРУЗ` — `ui_inventory_filter_category_name_cargo,P` | `alerts.title.haul`, `alerts.note.haul` |
| Doors | `ДВЕРИ` — `ui_label_doors` | `btn.doors`, `mfd.title_gear` |
| Gear / Landing Gear | `ШАССИ` — `flightHUD_Label_GEAR` | `fv.gear`, `btn.gear`, `fv.speed_gear`, `alerts.note.gearup` |
| Armistice Zone | `В ЗОНЕ ПЕРЕМИРИЯ` — `interaction_condition_dropItem_inGreenZone` | `foot.armistice_zone`, `alerts.title.zones`, `alerts.note.zones` |
| Monitored Space | `КОНТРОЛИРУЕМОЕ ПРОСТРАНСТВО` — `Hints_Monitored_Title` | `foot.monitored`, `alerts.note.zones`, `help.tab.foot` |
| Power Plant | `ЭНЕРГОУСТАНОВКИ` — `item_TypePowerPlant` | `power.powerplants` |
| Coolers | `ОХЛАДИТЕЛИ` — `ui_inventory_filter_category_name_vehicle_cooler` | `power.coolers` |
| Life Support | `Жизнеобеспечение` — `DXSM_SSCV_KRIG_OEM_UI_Life_Support,P` | `power.life_support` |
| Gravity Generator | `ГЕНЕРАТОРЫ ГРАВИТАЦИИ` — `item_TypeGravityGenerator` | `power.gravity` |
| Gravity Compensation (status) | `КОМПЕНСАЦИЯ ГРАВИТАЦИИ` — `ui_v_ifcs_toggle_gravity_compensation` | `ifcs.gravity_comp` |
| Landing Assist | `Помощь при посадке` — `DXSM_SSCV_KRIG_OEM_UI_Systems_Landing_Assist_Engaged,P` | `ifcs.landing_assist` |
| Wind Compensation | `КОМПЕНСАЦИЯ ВЕТРА` — `ui_mfd_config_ifcs_wind_compensation` | `ifcs.wind_comp` |

## Что осталось вне правки

- Английский `en.json` и `cockpit/static/index.html` не менялись: фразовый проход
  продолжает сопоставлять английские значения с русскими переводами по ключам.
- `throttle.detent_help` («порог форсажа») оставлен как есть: в игровых обучающих
  текстах `afterburner` тоже называется «форсажем» (например,
  `Tut03_Part02_Hint13_Boost_Title`: `ПОЛЁТ — ФОРСАЖ`), хотя HUD-подпись `BOOST`
  в игре — «УСКОРЕНИЕ». Это разные английские термины, а не одна замена по всему файлу.
- Короткие подписи были проверены отдельно: `Компенсация G`, `Ограничитель`,
  `Доп. HUD`, `Режим тяги`, `Замки люков` заменены на игровые формулировки
  (см. таблицу выше). `Лимит ±`, `Опережение / отставание` и `Интерфейс оружия`
  оставлены как компактные подписи действий, чьи полные игровые названия длиннее
  и не помещаются в кнопку 12 px без сокращения.
- Для `Shield emitters` точной отдельной строки в `global.ini` не нашлось;
  `power.shield_emitters` («Излучатели щитов») не менялся. Термины вне домена
  (общие кнопки, настройки, апдейтер, сервер) и намеренно английские имена,
  бренды, аббревиатуры и единицы не переводились.
- Проверка — статическая, по каталогам и тестам `python tests/test_i18n.py`,
  `python tests/test_docs.py`, `git diff --check`; визуальная проверка в live-игре
  и собранном exe не проводилась. Для кнопок учтены `white-space:nowrap` и
  `text-overflow:ellipsis` из CSS, но фактические ширины подписей в браузере не
  замерялись; при переносе в собранный exe стоит взглянуть на вкладку «Полёт».
