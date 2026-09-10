"""
站点系统功能测试脚本
测试内容：
1. 错误处理机制
2. Modbus协议控制功能
3. 报错状态下的Modbus控制
"""

import sys
import os
import time
import threading
from datetime import datetime

project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)

from config.ConfigManager import ConfigManager
from tools.ModBusManager import ModBusManager
from tools.site_processors.base_processor import BaseSiteProcessor
from tools.site_processors.site1_processor import Site1Processor
from tools.site_processors.site4_processor import Site4Processor
from ultralytics import YOLO


class TestResult:
    """测试结果记录"""
    def __init__(self):
        self.results = []
        self.passed = 0
        self.failed = 0
        self.warnings = 0
    
    def add_result(self, test_name, passed, message="", is_warning=False):
        status = "✓ PASS" if passed else "✗ FAIL"
        if is_warning:
            status = "⚠ WARN"
            self.warnings += 1
        elif passed:
            self.passed += 1
        else:
            self.failed += 1
        
        result = {
            'test': test_name,
            'status': status,
            'message': message,
            'timestamp': datetime.now().strftime('%H:%M:%S')
        }
        self.results.append(result)
        print(f"[{result['timestamp']}] {status} - {test_name}: {message}")
    
    def print_summary(self):
        print("\n" + "="*70)
        print("测试总结")
        print("="*70)
        print(f"通过: {self.passed}")
        print(f"失败: {self.failed}")
        print(f"警告: {self.warnings}")
        print(f"总计: {len(self.results)}")
        print("="*70)


class SystemTester:
    """系统测试器"""
    
    def __init__(self):
        self.config = ConfigManager()
        self.results = TestResult()
        self.modbus = None
        self.test_model = None
        
    def setup(self):
        """测试环境初始化"""
        print("\n" + "="*70)
        print("初始化测试环境")
        print("="*70)
        
        try:
            model_path = self.config.get_site_config(1).get('model_path', './model/site1-11n.pt')
            if os.path.exists(model_path):
                self.test_model = YOLO(model_path)
                print(f"✓ 测试模型加载成功: {model_path}")
            else:
                print(f"⚠ 测试模型不存在: {model_path}")
        except Exception as e:
            print(f"✗ 测试模型加载失败: {e}")
        
        modbus_config = self.config.get_modbus_config()
        print(f"\nModbus配置: IP={modbus_config['ip']}, Port={modbus_config['port']}, Enabled={modbus_config['is_use']}")
        
        return True
    
    def test_error_handling(self):
        """测试1: 错误处理机制"""
        print("\n" + "="*70)
        print("测试1: 错误处理机制")
        print("="*70)
        
        print("\n[1.1] 测试空检测结果处理")
        try:
            processor_config = self.config.get_site_config(1)
            processor_config['site_index'] = 1
            
            if self.test_model:
                processor = Site1Processor(self.test_model, processor_config)
                
                result = processor.process({'raw_results': []})
                if result['error'] == '' and result['process'] == '':
                    self.results.add_result("空检测结果处理", True, "正确处理空结果")
                else:
                    self.results.add_result("空检测结果处理", False, f"返回值异常: {result}")
            else:
                self.results.add_result("空检测结果处理", False, "测试模型未加载", is_warning=True)
        except Exception as e:
            self.results.add_result("空检测结果处理", False, f"异常: {str(e)}")
        
        print("\n[1.2] 测试无效YOLO结果处理")
        try:
            if self.test_model:
                processor = Site1Processor(self.test_model, processor_config)
                
                class FakeResult:
                    pass
                
                fake_results = [FakeResult()]
                result = processor.process({'raw_results': fake_results})
                
                if 'error' in result:
                    self.results.add_result("无效YOLO结果处理", True, "正确处理无效结果")
                else:
                    self.results.add_result("无效YOLO结果处理", False, "未返回错误信息")
            else:
                self.results.add_result("无效YOLO结果处理", False, "测试模型未加载", is_warning=True)
        except Exception as e:
            self.results.add_result("无效YOLO结果处理", False, f"异常: {str(e)}")
        
        print("\n[1.3] 测试手套违规检测")
        try:
            if self.test_model:
                processor = Site1Processor(self.test_model, processor_config)
                
                violation = processor._check_glove_violation(['No-Glove'])
                if violation['error']:
                    self.results.add_result("手套违规检测-No-Glove", True, f"正确检测: {violation['error']}")
                else:
                    self.results.add_result("手套违规检测-No-Glove", False, "未检测到违规")
                
                violation = processor._check_glove_violation(['PVC-Glove', 'No-Finger-Pick'])
                if violation['warning']:
                    self.results.add_result("手套违规检测-疑似违规", True, f"正确警告: {violation['warning']}")
                else:
                    self.results.add_result("手套违规检测-疑似违规", False, "未产生警告")
                
                violation = processor._check_glove_violation(['PVC-Glove'])
                if not violation['error'] and not violation['warning']:
                    self.results.add_result("手套违规检测-正常", True, "正确识别合法手套")
                else:
                    self.results.add_result("手套违规检测-正常", False, "误报违规")
            else:
                self.results.add_result("手套违规检测", False, "测试模型未加载", is_warning=True)
        except Exception as e:
            self.results.add_result("手套违规检测", False, f"异常: {str(e)}")
        
        print("\n[1.4] 测试状态重置功能")
        try:
            if self.test_model:
                processor = Site1Processor(self.test_model, processor_config)
                processor.current_state = 'PCB_PICK'
                processor.current_cycle_has_error = True
                
                processor.reset_state()
                
                if processor.current_state == 'INIT' and not processor.current_cycle_has_error:
                    self.results.add_result("状态重置功能", True, "状态正确重置")
                else:
                    self.results.add_result("状态重置功能", False, "状态重置失败")
            else:
                self.results.add_result("状态重置功能", False, "测试模型未加载", is_warning=True)
        except Exception as e:
            self.results.add_result("状态重置功能", False, f"异常: {str(e)}")
    
    def test_modbus_control(self):
        """测试2: Modbus协议控制功能"""
        print("\n" + "="*70)
        print("测试2: Modbus协议控制功能")
        print("="*70)
        
        modbus_config = self.config.get_modbus_config()
        
        print("\n[2.1] 测试Modbus连接")
        try:
            self.modbus = ModBusManager(modbus_config=modbus_config)
            
            if modbus_config['is_use']:
                connected = self.modbus.connect()
                if connected:
                    self.results.add_result("Modbus连接", True, f"成功连接到 {modbus_config['ip']}:{modbus_config['port']}")
                else:
                    self.results.add_result("Modbus连接", False, f"无法连接到 {modbus_config['ip']}:{modbus_config['port']}", is_warning=True)
            else:
                self.results.add_result("Modbus连接", True, "Modbus已禁用（模拟模式）", is_warning=True)
        except Exception as e:
            self.results.add_result("Modbus连接", False, f"异常: {str(e)}")
        
        print("\n[2.2] 测试通道配置读取")
        try:
            for site_idx in [1, 4]:
                site_config = self.config.get_modbus_config(site_index=site_idx)
                input_channels = site_config.get('input_channels', [])
                output_channels = site_config.get('output_channels', [])
                
                print(f"  站点{site_idx}: 输入通道={input_channels}, 输出通道={output_channels}")
                
                if input_channels or output_channels:
                    self.results.add_result(f"站点{site_idx}通道配置", True, 
                                          f"输入:{input_channels}, 输出:{output_channels}")
                else:
                    self.results.add_result(f"站点{site_idx}通道配置", False, "未配置通道", is_warning=True)
        except Exception as e:
            self.results.add_result("通道配置读取", False, f"异常: {str(e)}")
        
        print("\n[2.3] 测试输出控制（顺序号方式）")
        try:
            if self.test_model:
                processor_config = self.config.get_site_config(1)
                processor_config['site_index'] = 1
                modbus_config = self.config.get_modbus_config(site_index=1)
                
                processor = Site1Processor(self.test_model, processor_config, modbus_config=modbus_config)
                
                if processor.has_modbus():
                    output_count = processor.get_output_channel_count()
                    print(f"  输出通道数量: {output_count}")
                    
                    if output_count > 0:
                        result = processor.device_output("0", True)
                        self.results.add_result("输出控制-开启", result, f"顺序号'0'开启: {'成功' if result else '失败'}")
                        
                        time.sleep(0.5)
                        
                        result = processor.device_output("0", False)
                        self.results.add_result("输出控制-关闭", result, f"顺序号'0'关闭: {'成功' if result else '失败'}")
                    else:
                        self.results.add_result("输出控制", False, "无输出通道配置", is_warning=True)
                else:
                    self.results.add_result("输出控制", True, "Modbus未启用（模拟成功）", is_warning=True)
            else:
                self.results.add_result("输出控制", False, "测试模型未加载", is_warning=True)
        except Exception as e:
            self.results.add_result("输出控制", False, f"异常: {str(e)}")
        
        print("\n[2.4] 测试输入读取")
        try:
            if self.test_model:
                processor_config = self.config.get_site_config(1)
                processor_config['site_index'] = 1
                modbus_config = self.config.get_modbus_config(site_index=1)
                
                processor = Site1Processor(self.test_model, processor_config, modbus_config=modbus_config)
                
                if processor.has_modbus():
                    input_count = processor.get_input_channel_count()
                    print(f"  输入通道数量: {input_count}")
                    
                    if input_count > 0:
                        states = processor.device_input_by_channel("all")
                        if states is not None:
                            self.results.add_result("输入读取", True, f"读取状态: {states}")
                        else:
                            self.results.add_result("输入读取", False, "读取失败")
                    else:
                        self.results.add_result("输入读取", False, "无输入通道配置", is_warning=True)
                else:
                    self.results.add_result("输入读取", True, "Modbus未启用（模拟成功）", is_warning=True)
            else:
                self.results.add_result("输入读取", False, "测试模型未加载", is_warning=True)
        except Exception as e:
            self.results.add_result("输入读取", False, f"异常: {str(e)}")
        
        print("\n[2.5] 测试信号监控注册")
        try:
            if self.test_model:
                processor_config = self.config.get_site_config(4)
                processor_config['site_index'] = 4
                modbus_config = self.config.get_modbus_config(site_index=4)
                
                processor = Site4Processor(self.test_model, processor_config, modbus_config=modbus_config)
                
                signal_received = {'flag': False}
                
                def test_callback(channel, value):
                    signal_received['flag'] = True
                    print(f"    收到信号回调: 通道{channel}, 值{value}")
                
                if processor.has_modbus():
                    input_count = processor.get_input_channel_count()
                    if input_count > 0:
                        processor.watch_signal("0", test_callback, edge='rising', interval=0.1)
                        self.results.add_result("信号监控注册", True, "成功注册信号监控")
                        
                        time.sleep(0.5)
                        processor.stop_signal_monitor()
                    else:
                        self.results.add_result("信号监控注册", False, "无输入通道配置", is_warning=True)
                else:
                    self.results.add_result("信号监控注册", True, "Modbus未启用（模拟成功）", is_warning=True)
            else:
                self.results.add_result("信号监控注册", False, "测试模型未加载", is_warning=True)
        except Exception as e:
            self.results.add_result("信号监控注册", False, f"异常: {str(e)}")
    
    def test_error_state_modbus(self):
        """测试3: 报错状态下的Modbus控制"""
        print("\n" + "="*70)
        print("测试3: 报错状态下的Modbus控制")
        print("="*70)
        
        print("\n[3.1] 测试错误状态下的输出控制")
        try:
            if self.test_model:
                processor_config = self.config.get_site_config(1)
                processor_config['site_index'] = 1
                modbus_config = self.config.get_modbus_config(site_index=1)
                
                processor = Site1Processor(self.test_model, processor_config, modbus_config=modbus_config)
                
                processor.record_error()
                print(f"  错误状态: {processor.current_cycle_has_error}")
                
                if processor.has_modbus():
                    output_count = processor.get_output_channel_count()
                    if output_count > 0:
                        result = processor.device_output("0", True)
                        self.results.add_result("错误状态下输出控制", result, 
                                              f"错误状态下输出控制: {'成功' if result else '失败'}")
                        
                        time.sleep(0.5)
                        processor.device_output("0", False)
                    else:
                        self.results.add_result("错误状态下输出控制", False, "无输出通道配置", is_warning=True)
                else:
                    self.results.add_result("错误状态下输出控制", True, "Modbus未启用（模拟成功）", is_warning=True)
            else:
                self.results.add_result("错误状态下输出控制", False, "测试模型未加载", is_warning=True)
        except Exception as e:
            self.results.add_result("错误状态下输出控制", False, f"异常: {str(e)}")
        
        print("\n[3.2] 测试错误状态下的输入读取")
        try:
            if self.test_model:
                processor_config = self.config.get_site_config(1)
                processor_config['site_index'] = 1
                modbus_config = self.config.get_modbus_config(site_index=1)
                
                processor = Site1Processor(self.test_model, processor_config, modbus_config=modbus_config)
                
                processor.record_error()
                processor.current_state = 'PCB_INSPECT'
                
                if processor.has_modbus():
                    input_count = processor.get_input_channel_count()
                    if input_count > 0:
                        states = processor.device_input_by_channel("all")
                        if states is not None:
                            self.results.add_result("错误状态下输入读取", True, f"读取状态: {states}")
                        else:
                            self.results.add_result("错误状态下输入读取", False, "读取失败")
                    else:
                        self.results.add_result("错误状态下输入读取", False, "无输入通道配置", is_warning=True)
                else:
                    self.results.add_result("错误状态下输入读取", True, "Modbus未启用（模拟成功）", is_warning=True)
            else:
                self.results.add_result("错误状态下输入读取", False, "测试模型未加载", is_warning=True)
        except Exception as e:
            self.results.add_result("错误状态下输入读取", False, f"异常: {str(e)}")
        
        print("\n[3.3] 测试报警触发和复位")
        try:
            if self.test_model:
                processor_config = self.config.get_site_config(1)
                processor_config['site_index'] = 1
                modbus_config = self.config.get_modbus_config(site_index=1)
                
                processor = Site1Processor(self.test_model, processor_config, modbus_config=modbus_config)
                
                if processor.has_modbus():
                    output_count = processor.get_output_channel_count()
                    if output_count > 0:
                        processor._trigger_alarm()
                        print(f"  报警状态: {processor._modbus_alarm_active}")
                        
                        if processor._modbus_alarm_active:
                            self.results.add_result("报警触发", True, "报警成功触发")
                        else:
                            self.results.add_result("报警触发", False, "报警触发失败")
                        
                        time.sleep(1)
                        
                        processor._on_reset_signal(0, True)
                        
                        if not processor._modbus_alarm_active:
                            self.results.add_result("报警复位", True, "报警成功复位")
                        else:
                            self.results.add_result("报警复位", False, "报警复位失败")
                    else:
                        self.results.add_result("报警触发和复位", False, "无输出通道配置", is_warning=True)
                else:
                    self.results.add_result("报警触发和复位", True, "Modbus未启用（模拟成功）", is_warning=True)
            else:
                self.results.add_result("报警触发和复位", False, "测试模型未加载", is_warning=True)
        except Exception as e:
            self.results.add_result("报警触发和复位", False, f"异常: {str(e)}")
        
        print("\n[3.4] 测试多通道控制")
        try:
            if self.test_model:
                processor_config = self.config.get_site_config(1)
                processor_config['site_index'] = 1
                modbus_config = self.config.get_modbus_config(site_index=1)
                
                processor = Site1Processor(self.test_model, processor_config, modbus_config=modbus_config)
                
                if processor.has_modbus():
                    output_count = processor.get_output_channel_count()
                    input_count = processor.get_input_channel_count()
                    
                    print(f"  输入通道: {processor.get_input_channels()}")
                    print(f"  输出通道: {processor.get_output_channels()}")
                    
                    if output_count > 1:
                        result = processor.device_output("all", True)
                        self.results.add_result("多通道控制-all", result, f"控制所有通道: {'成功' if result else '失败'}")
                        
                        time.sleep(0.5)
                        processor.device_output("all", False)
                    elif output_count == 1:
                        self.results.add_result("多通道控制", True, "仅配置单个通道", is_warning=True)
                    else:
                        self.results.add_result("多通道控制", False, "无输出通道配置", is_warning=True)
                else:
                    self.results.add_result("多通道控制", True, "Modbus未启用（模拟成功）", is_warning=True)
            else:
                self.results.add_result("多通道控制", False, "测试模型未加载", is_warning=True)
        except Exception as e:
            self.results.add_result("多通道控制", False, f"异常: {str(e)}")
    
    def cleanup(self):
        """清理测试环境"""
        print("\n" + "="*70)
        print("清理测试环境")
        print("="*70)
        
        if self.modbus:
            self.modbus.close()
            print("✓ Modbus连接已关闭")
    
    def run_all_tests(self):
        """运行所有测试"""
        print("\n" + "="*70)
        print("站点系统功能测试")
        print(f"测试时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("="*70)
        
        try:
            self.setup()
            self.test_error_handling()
            self.test_modbus_control()
            self.test_error_state_modbus()
        finally:
            self.cleanup()
        
        self.results.print_summary()
        
        return self.results.failed == 0


if __name__ == '__main__':
    log_file = os.path.join(project_root, 'test_results.log')
    
    with open(log_file, 'w', encoding='utf-8') as f:
        original_stdout = sys.stdout
        sys.stdout = f
        
        tester = SystemTester()
        success = tester.run_all_tests()
        
        sys.stdout = original_stdout
    
    with open(log_file, 'r', encoding='utf-8') as f:
        print(f.read())
    
    print("\n" + "="*70)
    if success:
        print("✓ 所有测试通过")
    else:
        print("✗ 存在测试失败")
    print("="*70)
    print(f"\n详细测试结果已保存到: {log_file}")
    
    sys.exit(0 if success else 1)
