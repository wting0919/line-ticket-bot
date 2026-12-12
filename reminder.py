import config

from datetime import datetime, timedelta

from data import (
    supabase,
    load_data,
    update_show,
)

from utils import (
    parse_date,
    parse_datetime,
    get_last_show_date,
    split_show_dates,
)

from today_card import build_today_card

from reminder_card import (
    build_tomorrow_ticket_card,
    build_ticket_countdown_card,
    build_pickup_reminder_card,
    build_show_day_reminder_card,
)


# =====================
# 演出名稱
# =====================

def get_show_name(show):
    """
    取得演出名稱。

    活動名稱 = 完整演出名稱。
    """

    activity_name = (
        show.get("活動名稱") or ""
    ).strip()

    if activity_name:
        return activity_name

    return "未命名演出"


# =====================
# 提醒功能
# =====================

def check_reminders():

    now = datetime.now() + timedelta(hours=8)

    print("提醒檢查執行", now, flush=True)

    shows = load_data()

    for show in shows:

        reminder_defaults = {
            "前一天": False,
            "30分鐘": False,
            "10分鐘": False,
            "取票": False,
            "取票日期": {},
            "演出日": False,
        }

        if not isinstance(show.get("提醒"), dict):
            show["提醒"] = {}

        for reminder_key, default_value in reminder_defaults.items():
            show["提醒"].setdefault(
                reminder_key,
                default_value,
            )

        print(
            "提醒狀態：",
            f"{get_show_name(show)}｜"
            f"{show.get('活動', '')}",
            show["提醒"],
        )

        show.setdefault("搶票狀態", "待搶票")
        show.setdefault("取票狀態", "未取票")

        try:

            ticket_time = parse_datetime(
                show["搶票時間"]
            )

            # 前一天 21:00

            remind_date = ticket_time.date() - timedelta(days=1)

            remind_time = datetime.combine(
                remind_date,
                datetime.min.time()
            ).replace(
                hour=21,
                minute=0,
                second=0,
                microsecond=0,
            )

            already_reminded = show["提醒"].get(
                "前一天",
                False
            )

            ticket_status = show.get(
                "搶票狀態",
                "待搶票"
            )

            print(
                "[前一天21:00提醒檢查]",
                f"演出={get_show_name(show)}",
                f"現在={now}",
                f"搶票時間={ticket_time}",
                f"提醒時間={remind_time}",
                f"已提醒={already_reminded}",
                f"搶票狀態={ticket_status}",
                flush=True,
            )

            # 到達前一天晚上 9 點後即可補發，
            # 但不能超過正式搶票時間。
            if (
                now >= remind_time
                and now < ticket_time
                and not already_reminded
                and ticket_status != "已搶票"
            ):

                print(
                    ">>> 符合前一天21:00提醒條件，準備推播",
                    flush=True,
                )

                try:

                    config.line_bot_api.push_message(
                        config.GROUP_ID,
                        build_tomorrow_ticket_card(show)
                    )

                except Exception as e:

                    print(
                        "前一天提醒推播失敗：",
                        repr(e),
                        flush=True,
                    )

                else:

                    show["提醒"]["前一天"] = True

                    try:

                        update_show(show)

                        print(
                            ">>> 前一天21:00提醒發送成功，狀態已更新",
                            flush=True,
                        )

                    except Exception as e:

                        print(
                            "前一天提醒已推播，但更新資料失敗：",
                            repr(e),
                            flush=True,
                        )

            else:

                print(
                    ">>> 前一天提醒未觸發",
                    f"已提醒={already_reminded}",
                    f"已搶票={ticket_status == '已搶票'}",
                    f"尚未到提醒時間={now < remind_time}",
                    f"已超過搶票時間={now >= ticket_time}",
                    flush=True,
                )

            diff = ticket_time - now

            print("=" * 50)
            print("現在時間：", now)
            print(
                "演出：",
                f"{get_show_name(show)}｜"
                f"{show.get('活動', '')}",
            )
            print("搶票時間：", ticket_time)
            print("剩餘：", diff)
            print("30分鐘：", show["提醒"]["30分鐘"])
            print("10分鐘：", show["提醒"]["10分鐘"])

            # 前30分鐘

            if (
                timedelta(minutes=29)
                <= diff
                < timedelta(minutes=31)
                and not show["提醒"]["30分鐘"]
                and show.get("搶票狀態") != "已搶票"
            ):

                print(">>> 發送30分鐘提醒")

                try:

                    config.line_bot_api.push_message(
                        config.GROUP_ID,
                        build_ticket_countdown_card(
                            show=show,
                            minutes=30,
                        )
                    )

                except Exception as e:

                    print(
                        "30分鐘提醒推播失敗：",
                        repr(e),
                        flush=True,
                    )

                else:

                    show["提醒"]["30分鐘"] = True
                    update_show(show)

            # 前10分鐘

            if (
                timedelta(minutes=9)
                <= diff
                < timedelta(minutes=11)
                and not show["提醒"]["10分鐘"]
                and show.get("搶票狀態") != "已搶票"
            ):

                print(">>> 發送10分鐘提醒")

                try:

                    config.line_bot_api.push_message(
                        config.GROUP_ID,
                        build_ticket_countdown_card(
                            show=show,
                            minutes=10,
                        )
                    )

                except Exception as e:

                    print(
                        "10分鐘提醒推播失敗：",
                        repr(e),
                        flush=True,
                    )

                else:

                    show["提醒"]["10分鐘"] = True
                    update_show(show)

        except Exception as e:

            print(
                f"提醒錯誤：{e}"
            )

        # =====================
        # 取票提醒
        # =====================

        if show.get("取票日期"):

            try:

                pickup_dates = split_show_dates(
                    show.get("取票日期", "")
                )

                pickup_flags = show["提醒"].get(
                    "取票日期",
                    {}
                )

                if not isinstance(pickup_flags, dict):
                    pickup_flags = {}

                # 舊資料相容：
                # 如果以前已經發送過取票提醒，
                # 將第一個日期視為已提醒。
                if (
                    show["提醒"].get("取票") is True
                    and not pickup_flags
                    and pickup_dates
                ):
                    pickup_flags[pickup_dates[0]] = True

                for pickup_date in pickup_dates:

                    # 這一天已經提醒過就跳過
                    if pickup_flags.get(pickup_date, False):
                        continue

                    pickup_time = parse_datetime(
                        f"{pickup_date} 13:00"
                    )

                    if pickup_time is None:
                        print(
                            "無法解析取票日期：",
                            pickup_date,
                            flush=True,
                        )
                        continue

                    if (
                        pickup_time <= now
                        < pickup_time + timedelta(minutes=2)
                        and show.get("搶票狀態") == "已搶票"
                        and show.get("取票狀態") != "已取票"
                    ):

                        print(
                            ">>> 發送取票提醒：",
                            pickup_date,
                            flush=True,
                        )

                        try:

                            config.line_bot_api.push_message(
                                config.GROUP_ID,
                                build_pickup_reminder_card(show),
                            )

                        except Exception as error:

                            print(
                                "取票提醒推播失敗：",
                                pickup_date,
                                repr(error),
                                flush=True,
                            )

                            continue

                        # 記錄這一天已經提醒
                        pickup_flags[pickup_date] = True

                        show["提醒"]["取票日期"] = pickup_flags

                        # 所有日期都提醒過，才將舊狀態設為 True
                        show["提醒"]["取票"] = all(
                            pickup_flags.get(d, False)
                            for d in pickup_dates
                        )

                        update_show(show)

                        # 取票人員通知
                        try:

                            ticket_master = (
                                show.get("搶票大師") or ""
                            ).strip()

                            pickup_person = (
                                show.get("取票人") or ""
                            ).strip()

                            if pickup_person:

                                if (
                                    ticket_master
                                    and ticket_master != pickup_person
                                ):

                                    config.push_mention_message(
                                        config.GROUP_ID,
                                        "🎯 取票序號出來囉～ 🐱",
                                        [ticket_master],
                                    )

                                    config.push_mention_message(
                                        config.GROUP_ID,
                                        "👤 記得去取票～",
                                        [pickup_person],
                                    )

                                else:

                                    config.push_mention_message(
                                        config.GROUP_ID,
                                        "👤 記得去取票～",
                                        [pickup_person],
                                    )

                        except Exception as error:

                            print(
                                "取票人員通知失敗：",
                                repr(error),
                                flush=True,
                            )

            except Exception as error:

                print(
                    "取票提醒處理錯誤：",
                    f"{get_show_name(show)}｜"
                    f"{show.get('活動', '')}",
                    repr(error),
                    flush=True,
                )

        # =====================
        # 演出日提醒
        # =====================

        try:

            show_dates = show.get(
                "演出日期",
                ""
            )

            date_values = split_show_dates(show_dates)

            is_show_day = False

            for date_value in date_values:

                parsed_show_date = parse_date(
                    date_value
                )

                if parsed_show_date is None:
                    continue

                if hasattr(
                    parsed_show_date,
                    "date",
                ):
                    parsed_date = (
                        parsed_show_date.date()
                    )
                else:
                    parsed_date = parsed_show_date

                if parsed_date == now.date():

                    is_show_day = True
                    break

            show_day_time = now.replace(
                hour=10,
                minute=0,
                second=0,
                microsecond=0,
            )

            if (
                is_show_day
                and show_day_time
                <= now
                < show_day_time + timedelta(minutes=1)
                and not show["提醒"]["演出日"]
            ):

                try:

                    config.line_bot_api.push_message(
                        config.GROUP_ID,
                        build_show_day_reminder_card(show)
                    )

                    show["提醒"]["演出日"] = True
                    update_show(show)

                    if (
                        show.get("搶票狀態") == "已搶票"
                        and show.get("取票狀態") != "已取票"
                    ):

                        ticket_master = show.get(
                            "搶票大師",
                            ""
                        ).strip()

                        pickup_person = show.get(
                            "取票人",
                            ""
                        ).strip()

                        if pickup_person:

                            if (
                                ticket_master
                                and ticket_master != pickup_person
                            ):

                                config.push_mention_message(
                                    config.GROUP_ID,
                                    "🎯 如果還沒提供取票序號，記得提供唷～ 🐱",
                                    [ticket_master],
                                )

                                config.push_mention_message(
                                    config.GROUP_ID,
                                    "👤 如果還沒取票，記得去取票唷～",
                                    [pickup_person],
                                )

                            else:

                                config.push_mention_message(
                                    config.GROUP_ID,
                                    "👤 如果還沒取票，記得去取票唷～",
                                    [pickup_person],
                                )

                except Exception as e:

                    print(
                        "演出日提醒推播失敗：",
                        repr(e),
                        flush=True,
                    )

        except Exception as e:

            print(
                "演出日提醒錯誤：",
                repr(e),
                flush=True,
            )


# =====================
# 今日重點
# =====================

def send_today_summary():

    try:

        config.line_bot_api.push_message(
            config.GROUP_ID,
            build_today_card()
        )

        print("今日待辦卡片已推送")

    except Exception as e:

        print(
            "今日待辦卡片推播失敗：",
            repr(e),
            flush=True,
        )


def clean_finished_shows():

    print("檢查過期演出")

    now = datetime.now() + timedelta(hours=8)

    shows = load_data()

    keep_shows = []

    for show in shows:

        try:

            last_show_date = parse_date(
                get_last_show_date(show)
            )

            delete_date = (
                last_show_date +
                timedelta(days=3)
            )

            if now.date() <= delete_date.date():

                keep_shows.append(show)

            else:

                print(
                    "🗑️ 已自動清除：",
                    f"{get_show_name(show)}｜"
                    f"{show.get('活動', '')}",
                )

        except Exception as e:

            print(
                "清除錯誤：",
                e
            )

            keep_shows.append(show)

    if len(keep_shows) != len(shows):

        # 刪除 Supabase 資料
        old_ids = [
            show["id"]
            for show in shows
            if show not in keep_shows
        ]

        for show_id in old_ids:

            try:

                supabase.table("shows") \
                    .delete() \
                    .eq("id", show_id) \
                    .execute()

                print(f"已刪除：{show_id}")

            except Exception as e:

                print(
                    "刪除失敗：",
                    repr(e),
                    flush=True,
                )

    print("清除完成")