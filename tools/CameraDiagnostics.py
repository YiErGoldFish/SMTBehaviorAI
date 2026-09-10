import cv2
import time
import logging
from typing import Dict, List, Tuple, Optional
from config.LoggerSetting import LOGGER, ERROR_LOGGER

class CameraDiagnostics:
    """
    摄像头诊断工具类，提供详细的摄像头连接状态检测和错误诊断
    """
    
    @staticmethod
    def diagnose_camera_connection(camera_url: str, timeout: int = 10) -> Dict[str, any]:
        """
        全面诊断摄像头连接状态
        
        :param camera_url: 摄像头URL
        :param timeout: 超时时间(秒)
        :return: 诊断结果字典
        """
        diagnosis_result = {
            'url_valid': False,
            'connection_success': False,
            'frame_capture_success': False,
            'properties_accessible': False,
            'error_details': [],
            'camera_info': {},
            'diagnosis_time': time.time()
        }
        
        cap = None
        try:
            # 1. 验证URL格式
            if not CameraDiagnostics._validate_url_format(camera_url):
                diagnosis_result['error_details'].append("URL格式无效")
                return diagnosis_result
            
            diagnosis_result['url_valid'] = True
            LOGGER.debug(f"开始诊断摄像头连接: {camera_url}")
            
            # 2. 尝试建立连接
            cap = cv2.VideoCapture(camera_url)
            if not cap.isOpened():
                diagnosis_result['error_details'].append("无法打开视频流 - 可能是网络连接问题或认证失败")
                return diagnosis_result
            
            diagnosis_result['connection_success'] = True
            
            # 3. 设置超时参数
            cap.set(cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, timeout * 1000)
            cap.set(cv2.CAP_PROP_READ_TIMEOUT_MSEC, timeout * 1000)
            
            # 4. 获取摄像头属性
            properties = CameraDiagnostics._get_camera_properties(cap)
            diagnosis_result['camera_info'] = properties
            diagnosis_result['properties_accessible'] = len(properties) > 0
            
            # 5. 测试帧捕获
            frame_success, frames_captured, frame_info = CameraDiagnostics._test_frame_capture(cap)
            diagnosis_result['frame_capture_success'] = frame_success
            diagnosis_result['frames_captured'] = frames_captured
            diagnosis_result['frame_info'] = frame_info
            
            # 6. 综合评估
            diagnosis_result['overall_status'] = CameraDiagnostics._assess_overall_status(diagnosis_result)
            
        except Exception as e:
            diagnosis_result['error_details'].append(f"诊断过程中发生异常: {str(e)}")
            ERROR_LOGGER.error(f"摄像头诊断异常: {str(e)}")
        finally:
            if cap:
                cap.release()
        
        return diagnosis_result
    
    @staticmethod
    def _validate_url_format(url: str) -> bool:
        """验证URL格式"""
        if not url or not isinstance(url, str):
            return False
        
        # 基本格式检查
        if url.startswith('rtsp://') or url.startswith('http://') or url.startswith('https://'):
            return True
        
        # 本地摄像头检查
        if url.isdigit():  # 数字表示本地摄像头索引
            return True
            
        return False
    
    @staticmethod
    def _get_camera_properties(cap) -> Dict[str, any]:
        """获取摄像头属性信息"""
        properties = {}
        try:
            prop_map = {
                cv2.CAP_PROP_FRAME_WIDTH: 'width',
                cv2.CAP_PROP_FRAME_HEIGHT: 'height',
                cv2.CAP_PROP_FPS: 'fps',
                cv2.CAP_PROP_BUFFERSIZE: 'buffer_size',
                cv2.CAP_PROP_OPEN_TIMEOUT_MSEC: 'open_timeout_ms',
                cv2.CAP_PROP_READ_TIMEOUT_MSEC: 'read_timeout_ms'
            }
            
            for prop_id, prop_name in prop_map.items():
                try:
                    value = cap.get(prop_id)
                    if value is not None and not (prop_name in ['width', 'height', 'fps'] and value <= 0):
                        properties[prop_name] = value
                except Exception:
                    pass  # 忽略单个属性获取失败
                    
        except Exception as e:
            ERROR_LOGGER.error(f"获取摄像头属性时发生异常: {str(e)}")
            
        return properties
    
    @staticmethod
    def _test_frame_capture(cap, frame_count: int = 3) -> Tuple[bool, int, Dict[str, any]]:
        """测试帧捕获功能"""
        success_count = 0
        frame_sizes = []
        capture_times = []
        
        try:
            for i in range(frame_count):
                start_time = time.time()
                ret, frame = cap.read()
                capture_time = time.time() - start_time
                
                if ret and frame is not None:
                    success_count += 1
                    frame_sizes.append(frame.shape)
                    capture_times.append(capture_time)
                else:
                    ERROR_LOGGER.warning(f"第{i+1}帧捕获失败")
                
                time.sleep(0.1)  # 短暂间隔
            
            frame_info = {
                'average_capture_time': sum(capture_times) / len(capture_times) if capture_times else 0,
                'frame_sizes': frame_sizes,
                'consistent_size': len(set(str(size) for size in frame_sizes)) <= 1 if frame_sizes else False
            }
            
            return success_count > 0, success_count, frame_info
            
        except Exception as e:
            ERROR_LOGGER.error(f"帧捕获测试异常: {str(e)}")
            return False, 0, {}
    
    @staticmethod
    def _assess_overall_status(diagnosis_result: Dict) -> str:
        """评估整体状态"""
        if not diagnosis_result['url_valid']:
            return 'INVALID_URL'
        elif not diagnosis_result['connection_success']:
            return 'CONNECTION_FAILED'
        elif not diagnosis_result['frame_capture_success']:
            return 'FRAME_CAPTURE_FAILED'
        elif diagnosis_result['frame_capture_success'] and diagnosis_result['properties_accessible']:
            return 'FULLY_FUNCTIONAL'
        else:
            return 'PARTIALLY_FUNCTIONAL'
    
    @staticmethod
    def get_diagnosis_report(diagnosis_result: Dict[str, any]) -> str:
        """生成人类可读的诊断报告"""
        report_lines = []
        report_lines.append("=" * 50)
        report_lines.append("摄像头连接诊断报告")
        report_lines.append("=" * 50)
        
        # 基本状态
        status_map = {
            'FULLY_FUNCTIONAL': '✅ 完全正常',
            'PARTIALLY_FUNCTIONAL': '⚠️ 部分功能正常',
            'FRAME_CAPTURE_FAILED': '❌ 帧捕获失败',
            'CONNECTION_FAILED': '❌ 连接失败',
            'INVALID_URL': '❌ URL格式无效'
        }
        
        overall_status = diagnosis_result.get('overall_status', 'UNKNOWN')
        report_lines.append(f"总体状态: {status_map.get(overall_status, '未知状态')}")
        
        # 详细信息
        report_lines.append(f"URL有效性: {'✅' if diagnosis_result['url_valid'] else '❌'}")
        report_lines.append(f"连接状态: {'✅' if diagnosis_result['connection_success'] else '❌'}")
        report_lines.append(f"帧捕获: {'✅' if diagnosis_result['frame_capture_success'] else '❌'}")
        report_lines.append(f"属性访问: {'✅' if diagnosis_result['properties_accessible'] else '❌'}")
        
        # 摄像头信息
        if diagnosis_result['camera_info']:
            report_lines.append("\n摄像头信息:")
            for key, value in diagnosis_result['camera_info'].items():
                report_lines.append(f"  {key}: {value}")
        
        # 帧信息
        if 'frames_captured' in diagnosis_result:
            report_lines.append(f"\n帧捕获情况: {diagnosis_result['frames_captured']}/3 帧成功")
            if 'frame_info' in diagnosis_result and diagnosis_result['frame_info']:
                frame_info = diagnosis_result['frame_info']
                report_lines.append(f"  平均捕获时间: {frame_info['average_capture_time']:.3f}秒")
                report_lines.append(f"  帧大小一致性: {'是' if frame_info['consistent_size'] else '否'}")
        
        # 错误详情
        if diagnosis_result['error_details']:
            report_lines.append("\n错误详情:")
            for error in diagnosis_result['error_details']:
                report_lines.append(f"  ❌ {error}")
        
        report_lines.append("=" * 50)
        
        return "\n".join(report_lines)
    
    @staticmethod
    def suggest_solutions(diagnosis_result: Dict[str, any]) -> List[str]:
        """根据诊断结果提供建议解决方案"""
        suggestions = []
        overall_status = diagnosis_result.get('overall_status', '')
        
        if overall_status == 'INVALID_URL':
            suggestions.extend([
                "检查摄像头URL格式是否正确",
                "确认RTSP URL中的特殊字符(@等)是否已正确编码",
                "验证用户名和密码是否正确"
            ])
        elif overall_status == 'CONNECTION_FAILED':
            suggestions.extend([
                "检查网络连接是否正常",
                "确认摄像头设备是否在线",
                "验证防火墙设置是否阻止了连接",
                "检查端口是否正确开放"
            ])
        elif overall_status == 'FRAME_CAPTURE_FAILED':
            suggestions.extend([
                "摄像头可能正在被其他程序占用",
                "检查摄像头硬件是否正常工作",
                "尝试降低分辨率或帧率设置",
                "确认编解码器支持情况"
            ])
        elif overall_status == 'PARTIALLY_FUNCTIONAL':
            suggestions.append("虽然可以连接，但可能存在性能问题，建议检查网络带宽")
        
        # 通用建议
        suggestions.extend([
            "尝试重启摄像头设备",
            "检查摄像头固件版本是否需要更新",
            "确认应用程序具有必要的权限"
        ])
        
        return suggestions