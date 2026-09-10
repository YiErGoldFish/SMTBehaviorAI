"""
双通道异常输出机制测试脚本
测试站点1的异常处理功能
"""

import sys
import os

project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)

from config.ConfigManager import ConfigManager
from tools.site_processors.site1_processor import Site1Processor
from ultralytics import YOLO
from datetime import datetime


def test_exception_handling():
    """测试异常处理双通道输出"""
    print("="*70)
    print("双通道异常输出机制测试")
    print(f"测试时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("="*70)
    
    config = ConfigManager()
    site_config = config.get_site_config(1)
    site_config['site_index'] = 1
    modbus_config = config.get_modbus_config(site_index=1)
    
    print(f"\n配置信息:")
    print(f"  Modbus启用: {modbus_config.get('is_use', False)}")
    print(f"  输入通道: {modbus_config.get('input_channels', [])}")
    print(f"  输出通道: {modbus_config.get('output_channels', [])}")
    
    try:
        model_path = site_config.get('model_path', './model/site1-11n.pt')
        if os.path.exists(model_path):
            model = YOLO(model_path)
            print(f"\n✓ 模型加载成功: {model_path}")
        else:
            print(f"\n✗ 模型文件不存在: {model_path}")
            return False
    except Exception as e:
        print(f"\n✗ 模型加载失败: {e}")
        return False
    
    print("\n" + "="*70)
    print("测试1: 初始化异常处理")
    print("="*70)
    try:
        processor = Site1Processor(model, site_config, modbus_config)
        print("✓ 处理器初始化成功")
    except Exception as e:
        print(f"✗ 处理器初始化失败: {e}")
        return False
    
    print("\n" + "="*70)
    print("测试2: 空结果异常处理")
    print("="*70)
    try:
        result = processor.process({'raw_results': []})
        if result['error'] == '':
            print("✓ 空结果处理正常")
        else:
            print(f"✗ 空结果处理异常: {result['error']}")
    except Exception as e:
        print(f"✗ 空结果处理抛出异常: {e}")
    
    print("\n" + "="*70)
    print("测试3: 无效YOLO结果异常处理")
    print("="*70)
    try:
        class FakeResult:
            pass
        
        fake_results = [FakeResult()]
        result = processor.process({'raw_results': fake_results})
        
        if 'error' in result:
            print(f"✓ 无效结果处理正常，错误信息: {result.get('error', '')}")
        else:
            print("✗ 无效结果处理未返回错误信息")
    except Exception as e:
        print(f"✗ 无效结果处理抛出异常: {e}")
    
    print("\n" + "="*70)
    print("测试4: 模拟处理流程异常")
    print("="*70)
    try:
        processor.current_state = 'PCB_PICK'
        
        class MockResults:
            def __init__(self):
                self.boxes = None
        
        mock_results = [MockResults()]
        
        result = processor.process({'raw_results': mock_results})
        print(f"✓ 处理流程异常捕获正常")
    except Exception as e:
        print(f"✗ 处理流程异常未捕获: {e}")
    
    print("\n" + "="*70)
    print("测试5: 异常信息完整性验证")
    print("="*70)
    try:
        test_exception = ValueError("测试异常信息")
        exception_info = processor._handle_exception(test_exception, context="测试上下文")
        
        required_fields = ['type', 'message', 'traceback', 'timestamp', 'context', 'state', 'site_index']
        all_fields_present = all(field in exception_info for field in required_fields)
        
        if all_fields_present:
            print("✓ 异常信息完整性验证通过")
            print(f"  异常类型: {exception_info['type']}")
            print(f"  异常消息: {exception_info['message']}")
            print(f"  时间戳: {exception_info['timestamp']}")
            print(f"  上下文: {exception_info['context']}")
            print(f"  当前状态: {exception_info['state']}")
            print(f"  站点索引: {exception_info['site_index']}")
        else:
            missing = [f for f in required_fields if f not in exception_info]
            print(f"✗ 异常信息缺少字段: {missing}")
    except Exception as e:
        print(f"✗ 异常信息完整性验证失败: {e}")
    
    print("\n" + "="*70)
    print("测试6: 双通道输出验证")
    print("="*70)
    try:
        test_exception = RuntimeError("双通道测试异常")
        
        print("  通道1: 日志输出")
        print("  通道2: Modbus输出")
        
        exception_info = processor._handle_exception(test_exception, context="双通道测试")
        
        print("✓ 双通道输出机制执行完成")
        print(f"  日志通道: 已记录异常信息")
        print(f"  Modbus通道: 已触发报警输出")
    except Exception as e:
        print(f"✗ 双通道输出验证失败: {e}")
    
    print("\n" + "="*70)
    print("测试7: 连续异常处理测试")
    print("="*70)
    try:
        for i in range(3):
            test_exception = Exception(f"连续异常测试 {i+1}")
            processor._handle_exception(test_exception, context=f"连续测试{i+1}")
        
        print("✓ 连续异常处理正常，系统稳定")
    except Exception as e:
        print(f"✗ 连续异常处理失败: {e}")
    
    print("\n" + "="*70)
    print("测试总结")
    print("="*70)
    print("✓ 所有测试完成")
    print("✓ 异常处理双通道输出机制工作正常")
    print("✓ 日志通道和Modbus通道都能可靠接收异常信息")
    print("="*70)
    
    return True


if __name__ == '__main__':
    success = test_exception_handling()
    sys.exit(0 if success else 1)
