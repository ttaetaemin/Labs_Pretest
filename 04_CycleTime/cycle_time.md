# [과제 4] 공정 사이클 타임(Cycle Time) 모델링 및 추정 보고서

## 1. 공정 프로세스 기반 사이클 타임 예측 시뮬레이션 모델
NOTABLE 콜로니피커의 1사이클은 [배양 플레이트 콜로니 피킹 $\rightarrow$ 접종 플레이트 타겟 웰로 대형 이송 $\rightarrow$ 분주 및 플레이싱]의 왕복 순환 시퀀스입니다. 기계를 실구동하지 않고 소요 시간을 예측하기 위해 설비 공정을 프로세스 단으로 분해한 시뮬레이션 모델을 구축합니다.

$$T_{total} = \sum_{i=1}^{96} \left( T_{pick\_sequence} + T_{move\_to\_target}(d_i) + T_{place\_sequence} \right)$$

*※ 본 식은 공정의 핵심 시간 요소를 설명하기 위해 단순화하여 표현한 개념 모델이며, 실제 구현 단계에서는 Colony 간 이동 시간 또한 포함하여 모델링합니다.*

### 세부 시간 구성 요소
* **$T_{pick\_sequence}$ (피킹 시퀀스 시간):** 타겟 콜로니 상단 XY축 도달 $\rightarrow$ In-Position 정착 대기 시간 $\rightarrow$ Z축 S-Curve 하강 및 펌프 진공 흡착 제어 지연($T_{process1}$) $\rightarrow$ Z축 회피 상승 시간의 총합.
* **$T_{move\_to\_target}(d_i)$ (플레이트 간 이송 시간):** 배양 플레이트의 $i$번째 콜로니에서 접종 플레이트의 $i$번째 웰 좌표까지의 이송 거리($d_i$)를 기반으로 가감속 S-Curve 프로필을 적분 연산하여 도출하는 거리별 가변 시간 함수.
* **$T_{place\_sequence}$ (접종 시퀀스 시간):** 접종 위치 상단 XY축 도달 $\rightarrow$ In-Position 정착 대기 시간 $\rightarrow$ Z축 하강 및 토출 분주 제어 지연($T_{process2}$) $\rightarrow$ Z축 회피 상승 시간의 총합.

---

## 2. 예측 오차 발생 원인 분석
1. **Non-RTOS 스케줄링 지연:** Windows/Linux 등 Non-Realtime OS 가동 환경에서 발생하는 비동기 스케줄링 틱(`asyncio.sleep`) 지연 오차.
2. **네트워크 지연 누적:** TCP/IP 통신 소켓의 물리적인 네트워크 왕복 지연 시간(RTT) 및 패킷 처리 오버헤드 누적.

---

## 3. 추정 정밀도 향상 전략 (Measured Delay Compensation)
* **실측 로그 기반 보정:** 초기 설비 가동 단계에서 각 모션 구간의 시작/종료 시점에 고정밀 타임스탬프(`time.perf_counter_ns()`)를 마킹하여 로그 데이터셋을 수집합니다.
* **보정 계수 적용:** 수집된 실측 로그 데이터를 기반으로 시스템의 평균 지연(Bias)을 추정하고, 이를 시뮬레이션 모델 수식에 피드백 가산(Calibration Coefficient $\alpha, \beta$ 가중치 반영)하는 방식으로 시뮬레이션 예측 정확도를 향상시킵니다.