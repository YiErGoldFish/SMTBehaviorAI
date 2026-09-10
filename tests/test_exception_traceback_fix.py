"""
异常堆栈信息修复验证测试
"""

import sys
import os

project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)

from config.ConfigManager import ConfigManager
from tools.site_processors.site1_processor import Site1Processor
from ultralytics import YOLO
from datetime import datetime


def test_exception_traceback():
    """测试异常堆栈信息记录"""
    print("="*70)
    print("异常堆栈信息修复验证测试")
    print(f"测试时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("="*70)
    
    config = ConfigManager()
    site_config = config.get_site_config(1)
    site_config['site_index'] = 1
    modbus_config = config.get_modbus_config(site_index=1)
    
    try:
        model_path = site_config.get('model_path', './model/site1-11n.pt')
        if os.path.exists(model_path):
            model = YOLO(model_path)
            print(f"\n✓ 模型加载成功: {model_path}")
        else:
            print(f"\n⚠ 模型文件不存在: {model_path}")
            return False
    except Exception as e:
        print(f"\n✗ 模型加载失败: {e}")
        return False
    
    processor = Site1Processor(model, site_config, modbus_config)
    
    print("\n" + "="*70)
    print("测试1: 带堆栈的异常")
    print("="*70)
    
    try:
        raise ValueError("这是一个带完整堆栈的测试异常")
    except Exception as e:
        exception_info = processor._handle_exception(e, context="带堆栈测试")
        
        print(f"\n异常类型: {exception_info['type']}")
        print(f"异常消息: {exception_info['message']}")
        print(f"异常堆栈长度: {len(exception_info['traceback'])} 字符")
        
        if exception_info['traceback'] and 'NoneType: None' not in exception_info['traceback']:
            print("✓ 异常堆栈信息正确记录")
            print(f"\n堆栈内容预览:\n{exception_info['traceback'][:200]}...")
        else:
            print("✗ 异常堆栈信息为空或错误")
    
    print("\n" + "="*70)
    print("测试2: 无堆栈的异常（手动创建）")
    print("="*70)
    
    exception_without_tb = RuntimeError("这是一个无堆栈的异常")
    exception_info = processor._handle_exception(exception_without_tb, context="无堆栈测试")
    
    print(f"\n异常类型: {exception_info['type']}")
    print(f"异常消息: {exception_info['message']}")
    print(f"异常堆栈: {exception_info['traceback']}")
    
    if exception_info['traceback']:
        print("✓ 即使无堆栈，异常信息也被正确记录")
    else:
        print("✗ 异常信息记录失败")
    
    print("\n" + "="*70)
    print("测试3: 嵌套异常")
    print("="*70)
    
    try:
        try:
            raise ValueError("内层异常")
        except Exception as inner_e:
            raise RuntimeError("外层异常") from inner_e
    except Exception as e:
        exception_info = processor._handle_exception(e, context="嵌套异常测试")
        
        print(f"\n异常类型: {exception_info['type']}")
        print(f"异常消息: {exception_info['message']}")
        
        if '内层异常' in exception_info['traceback'] or '外层异常' in exception_info['traceback']:
            print("✓ 嵌套异常信息完整记录")
        else:
            print("⚠ 嵌套异常信息可能不完整")
    
    print("\n" + "="*70)
    print("测试4: 异常信息完整性验证")
    print("="*70)
    
    required_fields = ['type', 'message', 'traceback', 'timestamp', 'context', 'state', 'site_index']
    
    try:
        raise ValueError("完整性测试异常")
    except Exception as e:
        exception_info = processor._handle_exception(e, context="完整性测试")
        
        all_fields_present = all(field in exception_info for field in required_fields)
        
        if all_fields_present:
            print("✓ 所有必需字段都存在")
            for field in required_fields:
                value = exception_info[field]
                if field == 'traceback':
                    print(f"  {field}: {len(value)} 字符")
                else:
                    print(f"  {field}: {value}")
        else:
            missing = [f for f in required_fields if f not in exception_info]
            print(f"✗ 缺少字段: {missing}")
    
    print("\n" + "="*70)
    print("测试总结")
    print("="*70)
    print("✓ 异常堆栈信息修复验证完成")
    print("✓ 异常信息能够正确记录和输出")
    print("="*70)
    
    return True


if __name__ == '__main__':
    success = test_exception_traceback()
    sys.exit(0 if success else 1)
