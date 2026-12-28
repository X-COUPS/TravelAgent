"""Closed-book labels for local historical snapshots, never current travel advice.
Country, question, literal relevant passages (OR), correct assertion, distractor.
"""
CASES = [
    ("NL","申请表可以使用别人的表格吗？",("do not use someone else’s form",),"申请表不应使用他人的表格。","申请表可以直接使用他人的表格。"),
    ("NO","旅游签证照片能修图吗？",("The photo must not be edited","不能修图"),"签证照片不能修图。","签证照片可以修图。"),
    ("NL","通过外部服务商递交时是否需要自行提交照片？",("through an external service provider, you do not need to submit a photo",),"通过外部服务商申请时无需自行提交照片。","通过外部服务商申请时必须自行提交照片。"),
    ("NO","旅游行程单需要使用什么语言？",("Travel itinerary (in English)","旅游行程单 （英语）"),"旅游行程单使用英语。","旅游行程单只能使用挪威语。"),
    ("NL","存款账户的银行对账单可以接受吗？",("Bank statements from a deposit account will not be accepted",),"存款账户的银行对账单不被接受。","存款账户的银行对账单可以被接受。"),
    ("NO","在校学生需要提交学生证的哪种版本？",("a copy of student card","学生证复印件"),"在校学生需提供学生证复印件。","在校学生无需提供学生证复印件。"),
    ("NL","交通预订需要已经付款的机票吗？",("You do not need a paid travel ticket",),"不需要已付款的机票。","必须提供已付款的机票。"),
    ("NO","机票预订单应该什么时候付款出票？",("Should not be bought before visa has been issued",),"机票应在签证颁发后再购买。","机票必须在签证颁发前购买。"),
    ("NL","护照最少有几页空白签证页？",("at least 2 empty visa pages",),"护照至少需要两页空白签证页。","护照至少需要四页空白签证页。"),
    ("NO","委托授权书是必交还是可选？",("Power of Attorney , Optional",),"委托授权书是可选的。","委托授权书对所有申请人均为必交。"),
    ("NL","签证照片尺寸是多少？",("3.5cm by 4.5cm",),"照片规格为3.5厘米乘4.5厘米。","照片规格为4厘米乘5厘米。"),
    ("NO","在职证明中有工资信息吗？",("years of employment, and salary","工作年限以及工资"),"在职证明要写明工资。","在职证明不可以写明工资。"),
    ("NL","普通旅游申请的医疗保险最低保额多少欧元？",("at least €30,000 in medical expenses",),"旅行医疗保险最低保额是三万欧元。","旅行医疗保险最低保额是五万欧元。"),
    ("NO","住宿证明要覆盖整个停留期间吗？",("Hotel reservations for the whole duration",),"酒店预订单需覆盖全部停留期。","酒店预订单只需覆盖抵达首晚。"),
    ("NL","银行流水覆盖几个月？",("bank statements from the last 3 months","bank statements from the previous 3 months"),"银行流水覆盖最近三个月。","银行流水覆盖最近十二个月。"),
    ("NO","申请表是否需要打印并签字？",("申请表须打印并签字",),"申请表需要打印并签字。","申请表无需打印或签字。"),
]
