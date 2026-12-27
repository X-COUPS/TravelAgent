"""Read-only planning scenarios based on confirmed trip fields."""
from datetime import timedelta
from decimal import Decimal, ROUND_DOWN

from .travel_context import TravelContext


def draft(trip: TravelContext, *, pending=False):
    lines = [trip.readiness()]
    if pending:
        lines.append("有待确认的修改，以下仅按已记录的行程计算。")
    start, end, days = trip.departure, trip.return_date, trip.stay_days
    if start and end:
        span = (end-start).days+1
        if days is not None and span != days:
            lines.append(f"往返日期含首尾共 {span} 天，记录的停留时间是 {days} 天。请核对是否包含在途时间，暂不计算日程和日均预算。")
            return "\n".join(lines)
        days = span
    elif start and days and 1<=days<=90:
        try:
            end = start+timedelta(days=days-1)
        except OverflowError:
            return "\n".join(lines+["日期超出范围，请核对出发日期。"])
        lines.append(f"若出发日算第 1 天且行程含往返，预计 {end} 返程，尚未写入行程。")
    if not days or not 1<=days<=90 or not trip.destinations:
        return "\n".join(lines)

    def label(day):
        when = start+timedelta(days=day-1) if start else None
        return f"第{day}天" + (f"（{when}）" if when else "")

    lines.append("行程草案（按含往返的自然日估算）")
    if days==1:
        lines.append(label(1)+"：先确认交通时间是否允许当天往返。")
    else:
        lines.append(label(1)+"：出发，留出抵达和入住时间。")
        if days>2:
            middle = label(2) if days==3 else label(2)+"至"+label(days-1)
            lines.append(middle+f"：可安排 {days-2} 天游览，城市间交通需从中扣除。")
        lines.append(label(days)+"：退房、前往返程交通站点，预留候车或值机时间。")
    total, flight = trip.budget_cny, trip.flight_budget_cny
    if total is None or total<=0 or (flight is not None and not 0<=flight<=total):
        return "\n".join(lines)
    lines.append("预算试算（按全团总额计算，不含实时报价）")
    available = total
    if flight is not None:
        available -= flight
        lines.append(f"按全团机票上限预留 {flight} 元后，住宿、餐饮、交通等共余 {available} 元。")
    else:
        lines.append("尚未预留机票费用，以下金额包含机票。")
    if trip.travelers:
        daily = (available / (days*trip.travelers)).quantize(Decimal("0.01"),rounding=ROUND_DOWN)
        lines.append(f"按 {trip.travelers} 人、{days} 天平摊，每人每天约 {daily} 元。")
    return "\n".join(lines)


def preview(text):
    """A separate scenario never merges with the active consultation."""
    import re
    from .applicant import ApplicantProfile
    from . import turn_rules as rules
    if re.search(rules.MAYBE,text) or rules.comparison(text):
        return "请每次提供一个明确的行程方案，方便独立试算。"
    if re.search(rules.PARTIAL,text):
        return "请补全年份，例如 2027-05-01出发。"
    try:
        trip = TravelContext().update(text)
        profile = ApplicantProfile()
        profile.update_turn(text)
        trip = trip.model_copy(update=dict(stay_days=profile.days,purpose=profile.purpose))
    except ValueError:
        return "无法试算，请核对日期先后、人数和金额。"
    return "独立试算，未修改当前行程。\n"+draft(trip)
