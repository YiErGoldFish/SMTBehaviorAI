"""
数据分析API服务
提供HTTP接口供前端网页获取真实统计数据
支持站点名称映射转换
"""

import json
import os
import sys
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
import threading
import traceback
from datetime import datetime

from config.LoggerSetting import LOGGER


class DataAPIHandler(BaseHTTPRequestHandler):
    """数据分析API请求处理器"""
    
    data_manager = None
    config_manager = None
    _name_mapping_cache = None
    _mapping_load_time = 0
    
    def log_message(self, format, *args):
        """自定义日志格式"""
        LOGGER.debug(f"API请求: {args[0]}")
    
    def _send_json_response(self, data, status=200):
        """发送JSON响应"""
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        # CORS: 限制来源为本地前端（Vite dev server 或打包后同源）
        origin = self.headers.get('Origin', '')
        if origin.startswith('http://localhost') or origin.startswith('http://127.0.0.1'):
            self.send_header('Access-Control-Allow-Origin', origin)
        else:
            self.send_header('Access-Control-Allow-Origin', 'http://localhost:5173')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False).encode('utf-8'))
    
    def _send_error(self, message, status=500):
        """发送错误响应"""
        self._send_json_response({'error': message, 'success': False}, status)
    
    def do_OPTIONS(self):
        """处理CORS预检请求"""
        origin = self.headers.get('Origin', '')
        self.send_response(200)
        if origin.startswith('http://localhost') or origin.startswith('http://127.0.0.1'):
            self.send_header('Access-Control-Allow-Origin', origin)
        else:
            self.send_header('Access-Control-Allow-Origin', 'http://localhost:5173')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()
    
    def _get_name_mapping(self):
        """
        获取站点名称映射（支持热更新）
        每次请求时重新读取配置文件，确保配置更新后实时生效
        
        :return: dict {内部标识符: 友好名称}
        """
        if self.config_manager:
            try:
                self.config_manager.reload_config()
                return self.config_manager.get_site_name_mapping()
            except Exception as e:
                LOGGER.warning(f"读取站点名称映射失败: {e}")
        return {}
    
    def _convert_site_name(self, internal_name):
        """
        将内部站点名称转换为友好名称
        
        :param internal_name: 内部标识符 (如: "站点1_63")
        :return: 友好名称 (如: "投板站-类型一")
        """
        if not internal_name:
            return internal_name
        
        mapping = self._get_name_mapping()
        
        if internal_name in mapping:
            return mapping[internal_name]
        
        if internal_name.startswith('站点') and '_' in internal_name:
            parts = internal_name.split('_')
            if len(parts) == 2:
                site_num = parts[0].replace('站点', '')
                generic_key = f'站点{site_num}'
                if generic_key in mapping:
                    return mapping[generic_key]
        
        return internal_name
    
    def do_GET(self):
        """处理GET请求"""
        try:
            parsed = urlparse(self.path)
            path = parsed.path
            query = parse_qs(parsed.query)
            
            if path == '/api/stats':
                self._handle_stats(query)
            elif path == '/api/sites':
                self._handle_sites()
            elif path == '/api/sites-from-excel':
                self._handle_sites_from_excel()
            elif path == '/api/site-groups':
                self._handle_site_groups()
            elif path == '/api/site-detail':
                self._handle_site_detail(query)
            elif path == '/api/shift-stats':
                self._handle_shift_stats(query)
            elif path == '/api/summary':
                self._handle_summary(query)
            elif path == '/api/trend':
                self._handle_trend(query)
            elif path == '/api/alarms':
                self._handle_alarms(query)
            elif path == '/api/drilldown':
                self._handle_drilldown(query)
            elif path == '/api/trend-analysis':
                self._handle_trend_analysis(query)
            elif path == '/api/site-comparison':
                self._handle_site_comparison(query)
            elif path == '/api/export':
                self._handle_export(query)
            elif path == '/api/health':
                self._send_json_response({'status': 'ok', 'success': True})
            elif path == '/api/reload_mapping':
                self._handle_reload_mapping()
            else:
                self._send_error('Not Found', 404)
                
        except Exception as e:
            LOGGER.error(f"API处理错误: {e}\n{traceback.format_exc()}")
            self._send_error(str(e))
    
    def _handle_reload_mapping(self):
        """手动刷新名称映射缓存"""
        self._name_mapping_cache = None
        mapping = self._get_name_mapping()
        self._send_json_response({
            'success': True,
            'message': '名称映射已刷新',
            'mapping_count': len(mapping)
        })
    
    def _handle_stats(self, query):
        """获取总体统计数据"""
        if not self.data_manager:
            self._send_error('数据管理器未初始化')
            return
        
        try:
            all_data = self.data_manager.get_all_data()
            
            total = 0
            correct = 0
            error = 0
            sites = []
            
            for sheet_name, records in all_data.items():
                site_total = 0
                site_correct = 0
                site_error = 0
                
                for record in records:
                    site_total += int(record.get('作业数量', 0))
                    site_correct += int(record.get('正确数量', 0))
                    site_error += int(record.get('失败数量', 0))
                
                total += site_total
                correct += site_correct
                error += site_error
                
                ng_rate = (site_error / site_total * 100) if site_total > 0 else 0
                sites.append({
                    'name': self._convert_site_name(sheet_name),
                    'internalName': sheet_name,
                    'total': site_total,
                    'correct': site_correct,
                    'error': site_error,
                    'ngRate': round(ng_rate, 2)
                })
            
            ng_rate = (error / total * 100) if total > 0 else 0
            
            self._send_json_response({
                'success': True,
                'data': {
                    'total': total,
                    'correct': correct,
                    'error': error,
                    'ngRate': round(ng_rate, 2),
                    'sites': sites
                }
            })
        except Exception as e:
            self._send_error(str(e))
    
    def _handle_sites(self):
        """获取各站点当前状态"""
        if not self.data_manager:
            self._send_error('数据管理器未初始化')
            return
        
        try:
            sites = []
            for site_index in sorted(self.data_manager.site_sheet_names.keys()):
                stats = self.data_manager.get_site_current_stats(site_index)
                sheet_name = self.data_manager.site_sheet_names.get(site_index, f'站点{site_index}')
                
                total = stats.get('total', 0) if stats else 0
                correct = stats.get('correct', 0) if stats else 0
                error = stats.get('error', 0) if stats else 0
                ng_rate = (error / total * 100) if total > 0 else 0
                
                friendly_name = self._convert_site_name(sheet_name)
                
                sites.append({
                    'id': site_index,
                    'name': friendly_name,
                    'internalName': sheet_name,
                    'total': total,
                    'correct': correct,
                    'error': error,
                    'ngRate': round(ng_rate, 2),
                    'status': 'running' if total > 0 else 'idle',
                    'lastUpdate': self.data_manager.last_settle_time or ''
                })
            
            self._send_json_response({
                'success': True,
                'data': sites
            })
        except Exception as e:
            self._send_error(str(e))
    
    def _handle_summary(self, query):
        """获取日期范围内的汇总数据"""
        if not self.data_manager:
            self._send_error('数据管理器未初始化')
            return
        
        try:
            start_date = query.get('start', [None])[0]
            end_date = query.get('end', [None])[0]
            
            summary = self.data_manager.get_summary_by_date_range(start_date, end_date)
            
            converted_summary = {}
            for date_str, shifts in summary.items():
                converted_summary[date_str] = {}
                for shift_name, sites in shifts.items():
                    converted_summary[date_str][shift_name] = {}
                    for site_name, data in sites.items():
                        friendly_name = self._convert_site_name(site_name)
                        converted_summary[date_str][shift_name][friendly_name] = data
            
            self._send_json_response({
                'success': True,
                'data': converted_summary
            })
        except Exception as e:
            self._send_error(str(e))
    
    def _handle_trend(self, query):
        """获取趋势数据"""
        if not self.data_manager:
            self._send_error('数据管理器未初始化')
            return
        
        try:
            days = int(query.get('days', [7])[0])
            
            from datetime import datetime, timedelta
            end_date = datetime.now().strftime('%Y-%m-%d')
            start_date = (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d')
            
            summary = self.data_manager.get_summary_by_date_range(start_date, end_date)
            
            dates = sorted(summary.keys())
            total_data = []
            correct_data = []
            error_data = []
            
            for date in dates:
                day_total = 0
                day_correct = 0
                day_error = 0
                
                for shift_data in summary[date].values():
                    for site_data in shift_data.values():
                        day_total += site_data.get('作业数量', 0)
                        day_correct += site_data.get('正确数量', 0)
                        day_error += site_data.get('失败数量', 0)
                
                total_data.append(day_total)
                correct_data.append(day_correct)
                error_data.append(day_error)
            
            formatted_dates = [d[5:] for d in dates]
            
            self._send_json_response({
                'success': True,
                'data': {
                    'dates': formatted_dates,
                    'totalData': total_data,
                    'correctData': correct_data,
                    'errorData': error_data
                }
            })
        except Exception as e:
            self._send_error(str(e))
    
    def _handle_sites_from_excel(self):
        """从Excel动态获取站点列表"""
        if not self.data_manager:
            self._send_error('数据管理器未初始化')
            return
        try:
            sites = self.data_manager.get_site_list_from_excel()
            for site in sites:
                site['name'] = self._convert_site_name(site['name'])
            self._send_json_response({'success': True, 'data': sites})
        except Exception as e:
            self._send_error(str(e))
    
    def _handle_site_groups(self):
        """
        获取站点分组信息（合并站点类型查看模式）
        将相同站点类型的不同sheet（如 站点1_63、站点1_62）归为同一组
        
        返回: {
            groups: [
                {
                    siteType: "站点1",
                    displayName: "投板站-类型一",
                    sheets: [
                        {sheetName: "站点1_63", displayName: "一线投板站", id: 1},
                        {sheetName: "站点1_62", displayName: "四线投板站", id: 5},
                        ...
                    ]
                },
                ...
            ]
        }
        """
        if not self.data_manager:
            self._send_error('数据管理器未初始化')
            return
        try:
            sites = self.data_manager.get_site_list_from_excel()
            name_mapping = self._get_name_mapping()
            
            groups_dict = {}
            for site in sites:
                sheet_name = site.get('sheetName', site.get('name', ''))
                site_id = site.get('id', 0)
                
                if sheet_name.startswith('站点') and '_' in sheet_name:
                    parts = sheet_name.split('_')
                    site_type = parts[0]
                else:
                    site_type = sheet_name
                
                display_name = name_mapping.get(sheet_name, self._convert_site_name(sheet_name))
                
                if site_type not in groups_dict:
                    generic_key = site_type
                    group_display = name_mapping.get(generic_key, self._convert_site_name(generic_key))
                    groups_dict[site_type] = {
                        'siteType': site_type,
                        'displayName': group_display,
                        'sheets': []
                    }
                
                groups_dict[site_type]['sheets'].append({
                    'sheetName': sheet_name,
                    'displayName': display_name,
                    'id': site_id
                })
            
            groups = sorted(groups_dict.values(), key=lambda g: g['siteType'])
            
            self._send_json_response({'success': True, 'data': {'groups': groups}})
        except Exception as e:
            LOGGER.error(f"获取站点分组失败: {e}")
            self._send_error(str(e))
    
    def _handle_site_detail(self, query):
        """
        获取指定站点（sheet）的详细数据（单独站点查看模式）
        
        参数:
            sheet: sheet名称（如"站点1_63"）
            start: 开始日期
            end: 结束日期
            group: 聚合维度 day/week/month
        
        返回: {
            sheetName: "站点1_63",
            displayName: "一线投板站",
            periods: [...],
            dayShift: {total:[], correct:[], error:[], ngRate:[]},
            nightShift: {total:[], correct:[], error:[], ngRate:[]},
            group: "day"
        }
        """
        if not self.data_manager:
            self._send_error('数据管理器未初始化')
            return
        try:
            sheet_name = query.get('sheet', [None])[0]
            start_date = query.get('start', [None])[0]
            end_date = query.get('end', [None])[0]
            group = query.get('group', ['day'])[0]
            
            if not sheet_name:
                self._send_error('缺少sheet参数')
                return
            
            if group not in ('day', 'week', 'month'):
                group = 'day'
            
            data = self.data_manager.get_single_sheet_stats(
                sheet_name=sheet_name,
                start_date=start_date,
                end_date=end_date,
                group=group
            )
            
            data['sheetName'] = sheet_name
            data['displayName'] = self._convert_site_name(sheet_name)
            data['group'] = group
            
            self._send_json_response({'success': True, 'data': data})
        except Exception as e:
            LOGGER.error(f"获取站点详情失败: {e}")
            self._send_error(str(e))
    
    def _handle_shift_stats(self, query):
        """获取白晚班统计数据（按时间维度聚合）"""
        if not self.data_manager:
            self._send_error('数据管理器未初始化')
            return
        try:
            start_date = query.get('start', [None])[0]
            end_date = query.get('end', [None])[0]
            sites_str = query.get('sites', [None])[0]
            group = query.get('group', ['day'])[0]
            
            site_indices = None
            if sites_str:
                site_indices = [int(s.strip()) for s in sites_str.split(',') if s.strip().isdigit()]
            
            if group not in ('day', 'week', 'month'):
                group = 'day'
            
            data = self.data_manager.get_shift_stats(
                start_date=start_date,
                end_date=end_date,
                site_indices=site_indices,
                group=group
            )
            
            for site in data.get('sites', []):
                site['name'] = self._convert_site_name(site['name'])
            
            self._send_json_response({'success': True, 'data': data})
        except Exception as e:
            self._send_error(str(e))
    
    def _handle_alarms(self, query):
        """获取报警历史（从日志读取）"""
        try:
            alarms = []
            # 正确解析日志目录（相对于项目根目录）
            if getattr(sys, 'frozen', False):
                base_dir = os.path.dirname(sys.executable)
            else:
                base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            log_dir = os.path.join(base_dir, 'log')
            
            # 读取今天的 error 日志文件
            today = datetime.now().strftime('%Y-%m-%d')
            log_file = os.path.join(log_dir, f'error_{today}.log')
            
            if os.path.exists(log_file):
                with open(log_file, 'r', encoding='utf-8') as f:
                    lines = f.readlines()[-50:]
                
                for i, line in enumerate(lines):
                    if 'ERROR' in line:
                        parts = line.split(' - ', 2)
                        if len(parts) >= 3:
                            alarms.append({
                                'id': i + 1,
                                'time': parts[0] if parts else '',
                                'type': 'ERROR',
                                'message': parts[-1].strip() if len(parts) > 2 else line.strip(),
                                'status': 'pending'
                            })
            
            self._send_json_response({
                'success': True,
                'data': alarms[-20:]
            })
        except Exception as e:
            self._send_error(str(e))
    
    def _handle_drilldown(self, query):
        """数据钻取端点"""
        if not self.data_manager:
            self._send_error('数据管理器未初始化')
            return
        try:
            period = query.get('period', [None])[0]
            shift = query.get('shift', [None])[0]
            site_index = query.get('site', [None])[0]
            if site_index:
                site_index = int(site_index)
            
            if not period:
                self._send_error('缺少period参数')
                return
            
            data = self.data_manager.get_drilldown_data(period, shift=shift, site_index=site_index)
            for r in data.get('records', []):
                r['siteName'] = self._convert_site_name(r['siteName'])
            
            self._send_json_response({'success': True, 'data': data})
        except Exception as e:
            self._send_error(str(e))
    
    def _handle_trend_analysis(self, query):
        """趋势分析端点"""
        if not self.data_manager:
            self._send_error('数据管理器未初始化')
            return
        try:
            start_date = query.get('start', [None])[0]
            end_date = query.get('end', [None])[0]
            sites_str = query.get('sites', [None])[0]
            window = int(query.get('window', [7])[0])
            
            site_indices = None
            if sites_str:
                site_indices = [int(s.strip()) for s in sites_str.split(',') if s.strip().isdigit()]
            
            data = self.data_manager.get_trend_analysis(
                start_date=start_date, end_date=end_date,
                site_indices=site_indices, window=window
            )
            self._send_json_response({'success': True, 'data': data})
        except Exception as e:
            self._send_error(str(e))
    
    def _handle_site_comparison(self, query):
        """站点对比分析端点"""
        if not self.data_manager:
            self._send_error('数据管理器未初始化')
            return
        try:
            start_date = query.get('start', [None])[0]
            end_date = query.get('end', [None])[0]
            
            data = self.data_manager.get_site_comparison(start_date=start_date, end_date=end_date)
            for site in data.get('sites', []):
                site['name'] = self._convert_site_name(site['name'])
            
            self._send_json_response({'success': True, 'data': data})
        except Exception as e:
            self._send_error(str(e))
    
    def _handle_export(self, query):
        """数据导出端点（返回CSV格式数据供前端下载）"""
        if not self.data_manager:
            self._send_error('数据管理器未初始化')
            return
        try:
            export_type = query.get('type', ['summary'])[0]
            start_date = query.get('start', [None])[0]
            end_date = query.get('end', [None])[0]
            
            if export_type == 'summary':
                summary = self.data_manager.get_summary_by_date_range(start_date, end_date)
                rows = []
                for date_str in sorted(summary.keys()):
                    for shift_name, sites in summary[date_str].items():
                        for site_name, data in sites.items():
                            rows.append({
                                'date': date_str,
                                'shift': shift_name,
                                'site': self._convert_site_name(site_name),
                                'total': data.get('作业数量', 0),
                                'correct': data.get('正确数量', 0),
                                'error': data.get('失败数量', 0),
                                'ngRate': data.get('NG率', 0)
                            })
                self._send_json_response({'success': True, 'data': rows})
            elif export_type == 'trend':
                data = self.data_manager.get_trend_analysis(start_date=start_date, end_date=end_date)
                self._send_json_response({'success': True, 'data': data})
            else:
                self._send_error(f'不支持的导出类型: {export_type}')
        except Exception as e:
            self._send_error(str(e))


class DataAPIServer:
    """数据分析API服务器"""
    
    _instance = None
    
    def __init__(self):
        if DataAPIServer._instance is not None:
            raise RuntimeError("DataAPIServer is a singleton!")
        DataAPIServer._instance = self
        
        self._server = None
        self._thread = None
        self._port = None
        self._running = False
    
    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance
    
    def start(self, data_manager, config_manager=None, port=8000):
        """启动API服务器"""
        if self._running:
            return self._port
        
        DataAPIHandler.data_manager = data_manager
        DataAPIHandler.config_manager = config_manager
        
        for try_port in range(port, port + 100):
            try:
                self._server = HTTPServer(('127.0.0.1', try_port), DataAPIHandler)
                self._port = try_port
                break
            except OSError:
                continue
        
        if self._server is None:
            LOGGER.error("无法找到可用端口启动API服务器")
            return None
        
        self._running = True
        self._thread = threading.Thread(target=self._run_server, daemon=True)
        self._thread.start()
        
        LOGGER.info(f"数据分析API服务器已启动，端口: {self._port}")
        return self._port
    
    def _run_server(self):
        """运行服务器"""
        try:
            self._server.serve_forever()
        except Exception as e:
            LOGGER.error(f"API服务器错误: {e}")
    
    def stop(self):
        """停止服务器"""
        if self._server:
            self._server.shutdown()
            self._running = False
            LOGGER.info("数据分析API服务器已停止")
    
    def get_port(self):
        """获取当前端口"""
        return self._port
    
    def is_running(self):
        """检查是否运行中"""
        return self._running
