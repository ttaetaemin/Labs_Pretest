import asyncio
import struct
from abc import ABC, abstractmethod
from typing import Dict, List, Optional

class DioCommunicationError(Exception):
    """DIO 통신 중 발생하는 예외 처리 클래스"""
    pass

class BaseEthernetDio(ABC):
    """FASTECH Ethernet DIO 제품군을 위한 최상위 비동기 추상 클래스"""

    HEADER = 0xAA
    RESERVED = 0x00

    # FASTECH User Library Manual 기준 Frame Types 설정
    FRAME_GET_INPUT = 0xC0   # FAS_GetInput
    FRAME_GET_OUTPUT = 0xC5  # FAS_GetOutput
    FRAME_SET_OUTPUT = 0xC6  # FAS_SetOutput

    def __init__(self, ip: str, port: int, timeout: float = 2.0, max_retries: int = 3, simulation_mode: bool = False) -> None:
        self.ip = ip
        self.port = port
        self.timeout = timeout
        self.max_retries = max_retries
        self.simulation_mode = simulation_mode  # 실제 장비 없을 시 우회하기 위한 시뮬레이션 플래그
        
        self._reader: Optional[asyncio.StreamReader] = None
        self._writer: Optional[asyncio.StreamWriter] = None
        self._sync_no: int = 0
        self._lock = asyncio.Lock()

        # 시뮬레이션 내부 저장용 가상 메모리 인터페이스
        self._sim_output_mask = 0x00000000
        self._sim_input_mask = 0x0000000F  # 상위 4개 핀 OFF, 하위 4개 핀 ON 상태 디폴트 가정

    @property
    @abstractmethod
    def total_inputs(self) -> int: pass

    @property
    @abstractmethod
    def total_outputs(self) -> int: pass

    def _next_sync_no(self) -> int:
        self._sync_no = (self._sync_no + 1) % 256
        return self._sync_no

    async def connect(self) -> None:
        """비동기 TCP 커넥션 수립"""
        if self.simulation_mode:
            print(f"[Simulation] 실제 연결을 건너뛰고 가상 구동을 개시합니다. ({self.ip}:{self.port})")
            return

        try:
            self._reader, self._writer = await asyncio.wait_for(
                asyncio.open_connection(self.ip, self.port), timeout=self.timeout
            )
        except Exception as e:
            raise DioCommunicationError(f"서버 연결 실패 ({self.ip}:{self.port}): {e}")

    async def disconnect(self) -> None:
        """연결 안전 종료 및 리소스 해제"""
        if self.simulation_mode:
            return

        if self._writer:
            self._writer.close()
            try:
                await self._writer.wait_closed()
            except Exception:
                pass
        self._reader = None
        self._writer = None

    async def _send_and_receive(self, frame_type: int, data: bytes = b"") -> bytes:
        """재시도 메커니즘 및 락이 포함된 핵심 프레임 송수신 트랜잭션 함수"""
        
        # 1. 시뮬레이션 모드 전용 하드웨어 가상화 흐름
        if self.simulation_mode:
            if frame_type == self.FRAME_SET_OUTPUT:
                set_mask, reset_mask = struct.unpack("<II", data)
                self._sim_output_mask |= set_mask
                self._sim_output_mask &= ~reset_mask
                return b""
            elif frame_type == self.FRAME_GET_OUTPUT:
                return struct.pack("<I", self._sim_output_mask)
            elif frame_type == self.FRAME_GET_INPUT:
                return struct.pack("<I", self._sim_input_mask)
            return b""

        # 2. 프로덕션 환경의 실 장비 통신 물리 레이어 처리
        async with self._lock:
            for attempt in range(1, self.max_retries + 1):
                try:
                    if not self._writer or self._writer.is_closing():
                        await self.connect()

                    sync_no = self._next_sync_no()
                    # Length = Sync No(1) + Reserved(1) + FrameType(1) + Data 길이
                    length = 1 + 1 + 1 + len(data)

                    # 송신 프레임 팩킹
                    header_packet = struct.pack("BBBBB", self.HEADER, length, sync_no, self.RESERVED, frame_type)
                    full_packet = header_packet + data

                    self._writer.write(full_packet)
                    await self._writer.drain()

                    # 수신 헤더 읽기
                    resp_header = await asyncio.wait_for(self._reader.readexactly(5), timeout=self.timeout)
                    r_header, r_length, r_sync, r_res, r_ftype = resp_header

                    if r_header != self.HEADER or r_sync != sync_no or r_ftype != frame_type:
                        raise DioCommunicationError("수신된 패킷 검증 오류(패킷 유실 혹은 Sync 불일치)")

                    # 가변 데이터 파싱
                    remaining_length = r_length - 3  # Sync, Reserved, FrameType 제외한 데이터 총합
                    payload = await asyncio.wait_for(self._reader.readexactly(remaining_length), timeout=self.timeout)

                    status = payload[0]
                    if status != 0x00:
                        raise DioCommunicationError(f"디바이스 하드웨어 에러 상태 반환: 상태코드 {hex(status)}")

                    return payload[1:] # 통신 상태 바이트를 제외한 순수 데이터 본문 리턴

                except (asyncio.TimeoutError, DioCommunicationError, IOError) as e:
                    if attempt == self.max_retries:
                        raise DioCommunicationError(f"최대 재시도 횟수({self.max_retries}) 초과 실패. 원인: {e}")
                    # 점진적 대기 시간을 적용한 재시도 지연 메커니즘
                    await asyncio.sleep(0.1 * (2 ** (attempt - 1)))

    async def get_input(self) -> Dict[int, bool]:
        """디지털 입력 포트의 전체 상태 조회"""
        res_data = await self._send_and_receive(self.FRAME_GET_INPUT)
        input_bits = struct.unpack("<I", res_data[0:4])[0]
        return {pin: bool(input_bits & (1 << pin)) for pin in range(self.total_inputs)}

    async def get_output(self) -> Dict[int, bool]:
        """디지털 출력 포트의 현재 상태 조회"""
        res_data = await self._send_and_receive(self.FRAME_GET_OUTPUT)
        output_bits = struct.unpack("<I", res_data[0:4])[0]
        return {pin: bool(output_bits & (1 << pin)) for pin in range(self.total_outputs)}

    async def set_output(
        self,
        set_pin_num: Optional[List[int]] = None,
        reset_pin_num: Optional[List[int]] = None) -> None:
        """디지털 출력 포트 다중 핀 On/Off 제어"""
        set_pin_list = set_pin_num or []
        reset_pin_list = reset_pin_num or []

        set_mask = 0
        reset_mask = 0
        for pin in set_pin_list: set_mask |= (1 << pin)
        for pin in reset_pin_list: reset_mask |= (1 << pin)
        data = struct.pack("<II", set_mask, reset_mask)
        await self._send_and_receive(self.FRAME_SET_OUTPUT, data)


class FASTECH_EthernetDio(BaseEthernetDio):
    """사전 테스트 타겟 모델 규격 클래스 (Ezi-IO-EN-I8O8 규격)"""
    def __init__(self, simulation_mode: bool = False) -> None:
        self.ip: str = "192.168.0.2"
        self.port: int = 2002
        super().__init__(ip=self.ip, port=self.port, simulation_mode=simulation_mode)

    @property
    def total_inputs(self) -> int: return 8

    @property
    def total_outputs(self) -> int: return 8


async def main():
    # 실제 장비가 존재하지 않는 로컬 PC 테스트 환경을 위해 시뮬레이션 모드를 활성화(True)하여 실행합니다.
    # 실 장비 매칭 운전 시에는 단순히 False로 설정하면 프로덕션 락 소켓 레이어로 동작합니다.
    dio = FASTECH_EthernetDio(simulation_mode=True)
    await dio.connect()
    
    delay = 0.1
    print("--- [시뮬레이션] 디지털 출력 전수 순차 ON 제어 시작 ---")
    for pin_num in range(8):
        await dio.set_output(set_pin_num=[pin_num])
        current_out = await dio.get_output()
        print(f"Pin {pin_num} HIGH 변경 감지 -> 출력 레지스터: {[p for p, val in current_out.items() if val]}")
        await asyncio.sleep(delay)
        
    print("\n--- [시뮬레이션] 디지털 출력 전수 순차 OFF 제어 시작 ---")
    for pin_num in range(8):
        await dio.set_output(reset_pin_num=[pin_num])
        current_out = await dio.get_output()
        print(f"Pin {pin_num} LOW 변경 감지 -> 출력 레지스터: {[p for p, val in current_out.items() if val]}")
        await asyncio.sleep(delay)

    print("\n--- [시뮬레이션] 디지털 입력 포트 상태 일괄 스캔 ---")
    print(await dio.get_input())
    await dio.disconnect()

if __name__ == "__main__":
    asyncio.run(main())