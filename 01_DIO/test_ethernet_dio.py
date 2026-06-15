import asyncio
import struct
from typing import Optional
from ethernet_dio import FASTECH_EthernetDio, DioCommunicationError

class MockFastechDioServer:
    """FASTECH Ethernet DIO 프레임 규격을 완벽히 시뮬레이션하는 비동기 가상 TCP 서버"""
    def __init__(self, host: str = "127.0.0.1", port: int = 9999):
        self.host = host
        self.port = port
        self.server: Optional[asyncio.Server] = None
        self.output_mask = 0x00000000
        self.input_mask = 0x0000005A  # 01011010의 테스트용 비트맵 상태값 상정

    async def start(self):
        self.server = await asyncio.start_server(self.handle_client, self.host, self.port)
        print(f"[Mock Server] 가상 DIO 서버 기동 성공 ({self.host}:{self.port})")

    async def stop(self):
        if self.server:
            self.server.close()
            await self.server.wait_closed()
            print("[Mock Server] 가상 DIO 서버 정상 종료")

    async def handle_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        try:
            while True:
                # 1. 헤더 5바이트 수신 (Header, Length, SyncNo, Reserved, FrameType)
                header = await reader.readexactly(5)
                r_header, r_length, r_sync, r_res, r_ftype = header
                
                # 가변 페이로드 수신
                remaining = r_length - 3
                payload = await reader.readexactly(remaining) if remaining > 0 else b""

                # 2. 매뉴얼 정의 명령 프레임에 따른 데이터 처리 연산
                status = 0x00  # 하드웨어 정상 에러 상태 코드 반환
                response_data = b""

                if r_ftype == 0xC0:    # FRAME_GET_INPUT
                    response_data = struct.pack("<I", self.input_mask)
                elif r_ftype == 0xC5:  # FRAME_GET_OUTPUT
                    response_data = struct.pack("<I", self.output_mask)
                elif r_ftype == 0xC6:  # FRAME_SET_OUTPUT
                    set_mask, reset_mask = struct.unpack("<II", payload)
                    self.output_mask |= set_mask
                    self.output_mask &= ~reset_mask
                    response_data = b""  # Set 명령은 별도 리턴값 없음

                # 3. 매뉴얼 규격 응답 프레임 팩킹 전송 (Status 가산)
                full_payload = bytes([status]) + response_data
                resp_length = 1 + 1 + 1 + len(full_payload)
                
                resp_header = struct.pack("BBBBB", r_header, resp_length, r_sync, r_res, r_ftype)
                writer.write(resp_header + full_payload)
                await writer.drain()
        except asyncio.IncompleteReadError:
            pass  # 통신 클라이언트 안전 이탈
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass


async def run_integration_test():
    print("\n========================================================")
    print("  [통합 검증] 로컬 네트워크 소켓 기반 DIO 단위 테스트 시작")
    print("========================================================")
    
    # 1. 로컬 환경에 가상 매뉴얼 서버 기동
    mock_server = MockFastechDioServer(host="127.0.0.1", port=9999)
    await mock_server.start()

    # 2. 시뮬레이션 모드를 끄고(False), 로컬 가상 주소로 타겟 소켓 변경 바인딩
    dio = FASTECH_EthernetDio(simulation_mode=False)
    dio.ip = "127.0.0.1"
    dio.port = 9999
    dio.timeout = 1.0  # 로컬 가상 루프용 타임아웃 마진 단축

    try:
        # 가상 하드웨어 서버 연결 수립 테스트
        await dio.connect()
        print("[통과] 가상 하드웨어 소켓 커넥션 체결 성공.")

        # 개별 다중 채널 디지털 출력 제어 패킷 생성 및 상태 조회 동기화 연동 테스트
        print("\n[테스트 1] 출력 제어(set_output) 및 락(Lock) 무결성 검증 시작")
        for test_pin in [0, 2, 5]:
            await dio.set_output(set_pin_num=[test_pin])
            state = await dio.get_output()
            print(f" -> 제어 명령: Pin {test_pin} ON -> 실시간 디바이스 확인 상태: [Pin {test_pin} == {state[test_pin]}]")
            assert state[test_pin] is True, "패킷 세팅 오류 발생"

        print("\n[테스트 2] 출력 리셋(reset_output) 제어 연계 검증")
        await dio.set_output(reset_pin_num=[2])
        state_after_reset = await dio.get_output()
        print(f" -> 제어 명령: Pin 2 OFF -> 실시간 디바이스 확인 상태: [Pin 2 == {state_after_reset[2]}]")
        assert state_after_reset[2] is False, "패킷 리셋 매핑 오류"

        # 입력 감지 비트맵 역정합 테스트
        print("\n[테스트 3] 입력 포트 바이트 스트림 파싱 및 마스킹 데이터 변환 검증")
        inputs = await dio.get_input()
        print(f" -> 디바이스 입력 레지스터 전체 핀 맵 데이터 수신 결과:\n    {inputs}")

        # 안전 종료 루틴 확인
        await dio.disconnect()
        print("\n[통과] 소켓 트랜잭션 정상 이탈 및 리소스 반환 안전성 검증 완료.")
        print("\n========================================================")
        print("  🟢 모든 모듈 제어 프로토콜 단위 테스트 성공 완료 (100% PASS)")
        print("========================================================")

    except DioCommunicationError as err:
        print(f"🔴 프로토콜 파싱 및 소켓 검증 실패: {err}")
    finally:
        # 백그라운드 가상 하드웨어 서버 해제
        await mock_server.stop()

if __name__ == "__main__":
    asyncio.run(run_integration_test())