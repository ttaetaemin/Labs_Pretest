Markdown
# [에이블랩스] NOTABLE Colony Picker 제어 SW 엔지니어 사전 테스트 답변지

본 리포지토리는 에이블랩스(ABLE Labs) 제어 소프트웨어 엔지니어 채용 전형의 사전 테스트 제출물입니다. 자동화 장비인 **NOTABLE 콜로니피커(Colony Picker)**를 주제로 한 총 5개의 과제에 대한 구현 코드 및 기술 설계 문서 세트를 포함하고 있습니다.

---

## 1. 프로젝트 디렉토리 구조 및 검증 항목

```text
ABLELabs_PreTest/
├── 01_DIO/                      # [과제 1] 모듈 통신 프로토콜 구현 (코딩)
│   ├── ethernet_dio.py          # asyncio 기반 FASTECH DIO 공통 및 모델 클래스 소스
│   ├── test_ethernet_dio.py     # Mock TCP 서버 및 비동기 소켓 통합 테스트 코드
│   └── README.md                # 프로토콜 설계 및 단위 테스트 검증 보고서
├── 02_Coordinate/               # [과제 2] 이미지-로봇 물리 좌표계 매핑 (설계)
│   └── coordinate_mapping.md    # Affine/Homography 모델 및 최소자승법 최적화 설계서
├── 03_Motion/                   # [과제 3] XY축 이송 경로 및 프로파일 설계 (설계)
│   └── motion_strategy.md       # S-Curve 가감속 및 2-opt TSP 시퀀스 경로 설계서
├── 04_CycleTime/                # [과제 4] 공정 사이클 타임 모델링 (설계)
│   └── cycle_time.md            # Non-RTOS 지연 요소 식별 및 실측 기반 보정 설계서
├── 05_Vision/                   # [과제 5] 비전 이미지 분석 및 콜로니 검출 (코딩)
│   ├── colony_detection.py      # OpenCV 파이프라인 기반 격자 분할 검출 구현 소스
│   ├── colonies.jpg             # 배양 플레이트 원본 입력 이미지 데이터
│   └── vision.md                # 이미지 전처리 임계값 필터링 및 시각화 기술서
└── README.md                    # 본 마스터 인덱스 문서
2. 과제별 핵심 요약
[과제 1] 모듈 통신 프로토콜 구현 (01_DIO/)
구현 상태: 소스 코드 구현 및 가상 환경 검증 완료

핵심 내용:

멀티태스크 환경에서 단일 소켓 접근 시 발생하는 패킷 오버랩 방지를 위해 asyncio.Lock() 기반 트랜잭션 직렬화 적용

지수 백오프(Exponential Backoff) 메커니즘을 내장한 연결 유효성 재시도 로직 구축

가상 TCP 서버(MockFastechDioServer)를 구축하여 로컬 루프백 소켓 통신 테스트 패스

[과제 2] 좌표계 매핑 및 캘리브레이션 (02_Coordinate/)
구현 상태: 기술 및 수학적 설계 모델 수립 완료

핵심 내용:

정적 일대일 평면 구조에 맞춘 Affine 변환 모델 채택 및 렌즈 왜곡 대응용 Homography 확장 설계

계측 노이즈 감소를 위한 다점 매칭 기반 최소자승법(Least Squares Method) 최적화 및 잔차 오차 검증 설계

[과제 3] XY축 이동 경로 설계 (03_Motion/)
구현 상태: 기구 진동 제어 및 알고리즘 모션 설계 완료

핵심 내용:

가속도 불연속성으로 인한 잔류 진동을 방지하기 위해 저크(Jerk) 제어가 포함된 S-Curve(7구간 가감속) 프로파일 설계

드라이버 피드백 신호인 'In-Position(정착 완료)' 상태를 연계한 하드웨어 인터록 구성

대량 이송 동선 최적화를 위한 2-opt 휴리스틱 알고리즘 기반 외판원 문제(TSP) 해결 전략 모델링

[과제 4] 시퀀스 예상 소요 시간 계산 (04_CycleTime/)
구현 상태: 수학적 공정 모델링 및 보정 알고리즘 설계 완료

핵심 내용:

피킹, S-Curve 가변 이송, 접종 시퀀스를 각 프로세스 타임 단위로 세분화한 시간 예측 모델 구축

OS 스케줄링 및 네트워크 통신에서 유발되는 실제 오차 원인을 Non-RTOS 틱 지연으로 식별

타임스탬프(time.perf_counter_ns()) 실측 로그 기반의 평균 지연 보정 계수(Measured Delay Compensation) 적용

[과제 5] 비전 이미지 분석 및 콜로니 검출 (05_Vision/)
구현 상태: 소스 코드 구현 및 시각화 아웃풋 도출 완료

핵심 내용:

오츠 이진화(Otsu) 및 모폴로지 윤곽선 추출 후 물리적 마진(INNER_MARGIN) 처리를 통한 플레이트 테두리 반사광 차단 파이프라인 구현

조도 불균일성에 대응하는 국소 영역 가우시안 적응형 이진화(cv2.adaptiveThreshold) 적용

2차 이미지 모멘트 기반 객체 중심점(Centroid) 정수 좌표계 매핑 및 표준 12×8 웰 플레이트 규격 격자 분할 방어 설계

중심 기준 벡터 확장 기법을 통한 패딩 적용형 컨벡스 헐(Expanded Convex Hull) 외곽선 시각화 렌더링 완료

3. 실행 및 테스트 방법 (구현 과제)
환경 요구사항
Python 3.10 이상

의존성 라이브러리: opencv-python, numpy (과제 5 실행 시 필요)

과제 1: 이더넷 DIO 소켓 통신 통합 테스트 실행
Bash
cd 01_DIO
python test_ethernet_dio.py
과제 5: OpenCV 콜로니 검출 및 시각화 스크립트 실행
Bash
cd 05_Vision
python colony_detection.py