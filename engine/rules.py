"""규칙 등록부. 계산 함수는 각 업종 파일에 그대로 두고, 여기서는 근거·시행 기간·검증 상태만 적는다.

검증 상태는 docs/rules_sources.md 기록을 따른다. 기록이 서로 다르면 낮은 쪽으로 적었다.
시행일을 원문에서 확인하지 못한 규칙은 effective_from을 비워 "미확인"으로 둔다.
"""
from .academy import academy_refund
from .common import SOURCES
from .core import register
from .dining import dining_refund
from .gym import gym_refund
from .lodging import lodging_cancel
from .prepay import SRC_INSTALLMENT, prepay_check
from .travel import SOURCE as SRC_TRAVEL
from .travel import travel_cancel
from .wedding import wedding_cancel

KFTC_2025_14 = "2025-12-18"  # 소비자분쟁해결기준 고시 제2025-14호 시행일

register("kr.consumer.gym.refund", "체육시설업 이용료 반환(중도 해지)", "소비자·환불",
         gym_refund, [SOURCES["gym_decree"]], verified="원문 대조 완료",
         notes=("2024-08-27 개정 별표 기준. 시행일은 원문에서 다시 확인해야 한다.",))

register("kr.education.academy.refund", "학원 교습비 반환", "소비자·환불",
         academy_refund, [SOURCES["academy_decree"]], verified="2차 자료 교차 확인",
         notes=("교육청 게시 별표로 대조함. 국가법령정보센터 원문 대조는 남아 있다.",))

register("kr.consumer.wedding.cancel", "예식장 계약 해제 위약금", "소비자·환불",
         wedding_cancel, [SOURCES["kftc_wedding"]], effective_from=KFTC_2025_14, verified="원문 대조 완료",
         notes=("권고 기준. 2025-12-18 전에 적용되던 옛 기준은 넣지 않았다.",))

register("kr.consumer.lodging.cancel", "숙박 예약 취소 환급", "소비자·환불",
         lodging_cancel, [SOURCES["kftc_lodging"]], effective_from=KFTC_2025_14, verified="원문 대조 완료",
         notes=("권고 기준. 공휴일 자동 판정은 2026~2027년만 들어 있다.",))

register("kr.consumer.dining.refund", "음식점 예약보증금 환급", "소비자·환불",
         dining_refund, [SOURCES["kftc_dining"]], effective_from=KFTC_2025_14, verified="2차 자료 교차 확인",
         notes=("취소 시점별 환급 비율은 고시 원문 재확인이 남아 있다.",))

register("kr.consumer.travel.cancel", "국외 패키지여행 취소 위약금", "소비자·환불",
         travel_cancel, [SRC_TRAVEL], verified="2차 자료 교차 확인",
         notes=("구간 비율의 원문 대조 기록이 문서마다 달라 낮은 쪽으로 적었다.",))

register("kr.consumer.installment.defense", "할부항변권 대상 여부", "소비자·결제",
         prepay_check, [SRC_INSTALLMENT], verified="원문 대조 완료",
         notes=("할부거래법 제16조와 시행령 제11조 조문 대조.",))
