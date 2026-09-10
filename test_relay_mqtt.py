"""
继电器 MQTT 模式测试脚本
用法：先配置继电器 MQTT 参数，然后运行此脚本测试
"""
import paho.mqtt.client as mqtt
import time

# MQTT Broker 配置
BROKER_HOST = "127.0.0.1"
BROKER_PORT = 1883

# 继电器订阅主题（需要和继电器配置一致）
RELAY_SUBSCRIBE_TOPIC = "device/relay/output/set"

# 继电器发布主题（用于接收状态）
RELAY_PUBLISH_TOPIC = "device/relay/input/status"

# Modbus RTU 指令模板（设备地址=1）
def build_coil_on_command(channel: int) -> str:
    """构建开启线圈指令（05功能码）"""
    # 格式: 设备地址(1) + 功能码(05) + 寄存器地址(2字节) + 值(FF00) + CRC(2字节)
    # 注意：这里需要计算CRC，简化版直接返回常见指令
    addr_high = (channel - 1) >> 8
    addr_low = (channel - 1) & 0xFF

    # 实际应用中需要计算CRC，这里用硬编码的示例
    common_commands = {
        1: "01050000FF00",    # 开启通道1（不含CRC）
        2: "01050001FF00",    # 开启通道2
        3: "01050002FF00",    # 开启通道3
        4: "01050003FF00",    # 开启通道4
    }

    if channel in common_commands:
        return common_commands[channel]
    else:
        print(f"警告：通道 {channel} 的CRC未计算，使用简化格式")
        return f"0105{addr_low:02X}FF00"

def build_coil_off_command(channel: int) -> str:
    """构建关闭线圈指令（05功能码）"""
    common_commands = {
        1: "010500000000",    # 关闭通道1（不含CRC）
        2: "010500010000",    # 关闭通道2
        3: "010500020000",    # 关闭通道3
        4: "010500030000",    # 关闭通道4
    }

    if channel in common_commands:
        return common_commands[channel]
    else:
        addr_low = (channel - 1) & 0xFF
        return f"0105{addr_low:02X}0000"

def build_register_on_command(channel: int) -> str:
    """构建开启保持寄存器指令（06功能码）"""
    # 格式: 01 06 00 00 00 01 + CRC
    common_commands = {
        1: "010600000001",    # 开启通道1
        2: "010600010001",    # 开启通道2
        3: "010600020001",    # 开启通道3
        4: "010600030001",    # 开启通道4
    }
    return common_commands.get(channel, f"0106{(channel-1):02X}0001")

def build_register_off_command(channel: int) -> str:
    """构建关闭保持寄存器指令（06功能码）"""
    common_commands = {
        1: "010600000000",    # 关闭通道1
        2: "010600010000",    # 关闭通道2
        3: "010600020000",    # 关闭通道3
        4: "010600030000",    # 关闭通道4
    }
    return common_commands.get(channel, f"0106{(channel-1):02X}0000")


class RelayMQTTController:
    def __init__(self):
        self.client = mqtt.Client(client_id="test_controller")
        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message
        self.connected = False

    def on_connect(self, client, userdata, flags, rc):
        if rc == 0:
            print("✓ 已连接到 MQTT Broker")
            self.connected = True
            # 订阅继电器发布的状态主题
            client.subscribe(RELAY_PUBLISH_TOPIC)
            print(f"✓ 已订阅状态主题: {RELAY_PUBLISH_TOPIC}")
        else:
            print(f"✗ 连接失败，错误码: {rc}")

    def on_message(self, client, userdata, msg):
        print(f"\n← 收到状态更新 [{msg.topic}]: {msg.payload.hex() if isinstance(msg.payload, bytes) else msg.payload}")

    def connect(self):
        print(f"正在连接 MQTT Broker: {BROKER_HOST}:{BROKER_PORT}")
        try:
            self.client.connect(BROKER_HOST, BROKER_PORT, 60)
            self.client.loop_start()
            time.sleep(1)  # 等待连接建立
            return self.connected
        except Exception as e:
            print(f"✗ 连接失败: {e}")
            return False

    def disconnect(self):
        self.client.loop_stop()
        self.client.disconnect()
        print("已断开连接")

    def turn_on(self, channel: int, method: str = "coil"):
        """开启指定通道

        Args:
            channel: 通道号 (1-48)
            method: "coil" 使用05功能码，"register" 使用06功能码
        """
        if not self.connected:
            print("✗ 未连接到 Broker")
            return False

        if method == "coil":
            payload = build_coil_on_command(channel)
        else:
            payload = build_register_on_command(channel)

        print(f"\n→ 发送开启指令 [通道{channel}]: {payload}")
        self.client.publish(RELAY_SUBSCRIBE_TOPIC, payload)
        return True

    def turn_off(self, channel: int, method: str = "coil"):
        """关闭指定通道"""
        if not self.connected:
            print("✗ 未连接到 Broker")
            return False

        if method == "coil":
            payload = build_coil_off_command(channel)
        else:
            payload = build_register_off_command(channel)

        print(f"\n→ 发送关闭指令 [通道{channel}]: {payload}")
        self.client.publish(RELAY_SUBSCRIBE_TOPIC, payload)
        return True

    def test_sequence(self):
        """测试序列：依次开关各通道"""
        print("\n" + "="*50)
        print("开始测试序列（依次开关通道1-4）")
        print("="*50)

        for ch in range(1, 5):
            # 开启
            self.turn_on(ch, method="coil")
            time.sleep(1)

            # 关闭
            self.turn_off(ch, method="coil")
            time.sleep(1)

        print("\n测试序列完成")


def main():
    print("="*60)
    print("继电器 MQTT 模式测试工具")
    print("="*60)
    print("\n前提条件：")
    print("1. 已安装并启动 Mosquitto Broker (127.0.0.1:1883)")
    print("2. 继电器已配置 MQTT-Client 模式")
    print("3. 继电器的订阅主题设置为:", RELAY_SUBSCRIBE_TOPIC)
    print("4. 继电器的发布主题设置为:", RELAY_PUBLISH_TOPIC)
    print("\n" + "="*60)

    controller = RelayMQTTController()

    if not controller.connect():
        print("\n连接失败，请检查：")
        print("1. Mosquitto 是否运行: net start mosquitto")
        print("2. 端口 1883 是否被占用")
        return

    try:
        print("\n选择测试方式：")
        print("1. 自动测试（依次开关通道1-4）")
        print("2. 手动控制")
        print("3. 退出")

        choice = input("\n请选择 [1-3]: ").strip()

        if choice == "1":
            controller.test_sequence()
        elif choice == "2":
            print("\n手动控制模式（输入格式: 通道号 操作，如 '1 on' 或 '2 off'）")
            print("输入 'q' 退出")

            while True:
                cmd = input("\n> ").strip().lower()
                if cmd == 'q':
                    break

                parts = cmd.split()
                if len(parts) != 2:
                    print("格式错误，示例: 1 on")
                    continue

                try:
                    channel = int(parts[0])
                    action = parts[1]

                    if action == "on":
                        controller.turn_on(channel)
                    elif action == "off":
                        controller.turn_off(channel)
                    else:
                        print("操作必须是 'on' 或 'off'")
                except ValueError:
                    print("通道号必须是数字")

        print("\n测试完成")

    except KeyboardInterrupt:
        print("\n\n用户中断")
    finally:
        controller.disconnect()


if __name__ == "__main__":
    main()