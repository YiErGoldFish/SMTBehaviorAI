"""
数据统计管理器
负责：
1. 定时结算数据（每天8:00白班开始 / 20:00晚班开始）
2. 将统计数据写入Excel文件
3. 提供数据分析查询接口
"""

import os
import time
from datetime import datetime, timedelta
from config.LoggerSetting import *
import threading


class DataStatsManager:
    """
    数据统计管理器
    
    功能：
    - 每天早上8点和晚上8点自动触发班次结算
    - 结算时将各站点统计数据写入Excel
    - 支持手动触发结算
    - 提供历史数据查询接口
    """
    
    # 班次切换时间：8:00(白班) / 20:00(晚班)
    SHIFT_MORNING = 8
    SHIFT_NIGHT = 20

    # 定时轮询间隔（秒）：检查班次是否切换
    CHECK_INTERVAL_SECONDS = 30

    # Excel表头
    EXCEL_HEADERS = ['日期', '白晚班', '作业数量', '正确数量', '失败数量', 'NG率']
    
    def __init__(self, config):
        """
        初始化数据统计管理器
        
        :param config: ConfigManager实例或配置字典
        """
        self.config = config if hasattr(config, 'get_data_config') else None

        # 站点名称映射 (site_index -> sheet_name)
        # 必须先于 _load_data_config()：后者创建Excel文件时需要Sheet映射
        self.site_sheet_names = {}
        self._init_site_sheets()

        self._load_data_config()
        
        # 各站点当前班次的统计数据缓存 {site_name: {'total': int, 'correct': int, 'error': int}}
        self.current_shift_stats = {}
        
        # 当前班次信息（业务日期 + 班次）
        self.current_date, self.current_shift = self._get_shift_key()
        # 已结算到的班次键，与当前班次键不一致即说明发生了换班
        self._active_shift_key = (self.current_date, self.current_shift)
        self.last_settle_time = None
        self._last_settle_attempt = None
        
        # 定时器线程
        self._timer_thread = None
        self._running = False
        self._lock = threading.Lock()
        self._file_lock = threading.Lock()  # Excel文件读写锁，防止并发IO冲突
        
        LOGGER.info(f"数据统计管理器初始化完成 | 数据路径: {self.data_path} | 文件: {self.excel_file}")
    
    def _load_data_config(self):
        """加载数据配置"""
        try:
            if self.config:
                data_cfg = self.config.get_data_config()
                self.data_path = data_cfg.get('data_path', './data')
                self.excel_name = data_cfg.get('excel_name', 'statistics.xlsx')
            else:
                self.data_path = './data'
                self.excel_name = 'statistics.xlsx'
            
            # 确保目录存在
            os.makedirs(self.data_path, exist_ok=True)
            self.excel_file = os.path.join(self.data_path, self.excel_name)
            
            # 确保Excel文件存在，不存在则创建
            self._ensure_excel_file()
            
        except Exception as e:
            LOGGER.warning(f"加载数据配置失败，使用默认值: {e}")
            self.data_path = './data'
            self.excel_file = os.path.join(self.data_path, 'statistics.xlsx')
            os.makedirs(self.data_path, exist_ok=True)
            self._ensure_excel_file()
    
    def _ensure_excel_file(self):
        """
        确保Excel文件存在、有效，且包含所有已配置站点的Sheet
        
        - 文件不存在 -> 新建并写入全部站点Sheet表头
        - 文件损坏   -> 删除后重建
        - 文件有效但缺Sheet（如配置新增了站点）-> 补齐缺失的Sheet
        """
        try:
            import openpyxl
        except ImportError:
            LOGGER.error("openpyxl未安装，Excel统计功能不可用，请运行: pip install openpyxl")
            return
        
        if os.path.exists(self.excel_file):
            wb = None
            try:
                wb = openpyxl.load_workbook(self.excel_file)
            except Exception as e:
                LOGGER.warning(f"Excel文件已损坏，将重建: {self.excel_file} ({e})")
                try:
                    os.remove(self.excel_file)
                except OSError:
                    pass
            
            if wb is not None:
                missing = [n for n in self.site_sheet_names.values() if n not in wb.sheetnames]
                if not missing:
                    wb.close()
                    return
                
                for sheet_name in missing:
                    self._create_site_sheet(wb, sheet_name)
                try:
                    wb.save(self.excel_file)
                    LOGGER.info(f"已为Excel补齐缺失的站点Sheet: {missing}")
                except PermissionError:
                    LOGGER.warning(f"Excel文件被占用，暂无法补齐Sheet（结算时会重试）: {self.excel_file}")
                except Exception as e:
                    LOGGER.error(f"补齐站点Sheet失败: {e}", exc_info=True)
                finally:
                    wb.close()
                return
        
        wb = openpyxl.Workbook()
        # 删除默认的Sheet
        if 'Sheet' in wb.sheetnames:
            del wb['Sheet']
        
        for site_index in sorted(self.site_sheet_names):
            self._create_site_sheet(wb, self.site_sheet_names[site_index])
        
        try:
            wb.save(self.excel_file)
            LOGGER.info(f"已创建新的Excel统计文件: {self.excel_file} | Sheet: {wb.sheetnames}")
        except PermissionError:
            LOGGER.error(f"创建Excel文件失败（目录不可写或文件被占用）: {self.excel_file}")
        except Exception as e:
            LOGGER.error(f"创建Excel文件失败: {e}", exc_info=True)
        finally:
            wb.close()
    
    def _create_site_sheet(self, wb, sheet_name):
        """在工作簿中新建站点Sheet并写入带样式的表头"""
        from openpyxl.styles import Font, Alignment, PatternFill
        
        ws = wb.create_sheet(title=sheet_name)
        header_font = Font(bold=True, color='FFFFFF')
        header_fill = PatternFill(start_color='4472C4', end_color='4472C4', fill_type='solid')
        header_alignment = Alignment(horizontal='center', vertical='center')
        
        for col_idx, header in enumerate(self.EXCEL_HEADERS, 1):
            cell = ws.cell(row=1, column=col_idx, value=header)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_alignment
        
        for col, width in zip('ABCDEF', (12, 8, 10, 10, 10, 10)):
            ws.column_dimensions[col].width = width
        
        return ws
    
    def _init_site_sheets(self):
        """初始化站点sheet名称映射（格式: 站点N_视频流尾号）"""
        url_tail = self._extract_url_tail()
        
        try:
            if self.config:
                sites = self.config.get_sites_config()
                for site_key, site_info in sites.items():
                    site_index = site_key.replace('site', '')
                    
                    if url_tail:
                        sheet_name = f'站点{site_index}_{url_tail}'
                    else:
                        sheet_name = site_info.get('name', f'站点{site_index}')
                    
                    self.site_sheet_names[int(site_index)] = sheet_name
            
            LOGGER.info(f"站点Sheet映射 (URL尾号={url_tail}): {self.site_sheet_names}")
        except Exception as e:
            LOGGER.warning(f"初始化站点Sheet映射失败: {e}")
            # 回退：从配置中动态获取站点数量
            if self.config:
                for i in self.config.get_site_indices():
                    self.site_sheet_names[i] = f'站点{i}'
            else:
                self.site_sheet_names[1] = '站点1'
    
    def _extract_url_tail(self):
        """
        从视频流URL提取IP地址尾号作为sheet名后缀
        
        例如: rtsp://admin:P_ss0001@192.168.1.65:554/Streaming/Channels/101
        提取IP尾号: 65
        
        :return: IP尾号字符串，失败返回空字符串
        """
        try:
            if self.config and hasattr(self.config, 'get_url'):
                url = self.config.get_url()
                if url:
                    import re
                    match = re.search(r'@(\d+\.\d+\.\d+\.(\d+))', url)
                    if match:
                        return match.group(2)
        except Exception as e:
            LOGGER.warning(f"提取IP尾号失败: {e}")
        return ''
    
    def _get_current_shift(self, now=None):
        """
        获取指定时刻所属班次
        :param now: 时刻，默认当前时间
        :return: '白班' 或 '晚班'
        """
        now = now or datetime.now()
        if self.SHIFT_MORNING <= now.hour < self.SHIFT_NIGHT:
            return '白班'
        return '晚班'
    
    def _get_business_date(self, now=None):
        """
        获取指定时刻所属班次的业务日期
        
        夜班跨零点（20:00~次日8:00），归属夜班开始的那一天：
        凌晨0:00~8:00 属于前一天。若按自然日记录，跨零点后结算的夜班会被写到
        错误的日期上，并在次日8:00结算真实夜班时被"同日期+班次覆盖"逻辑抹掉。
        
        :param now: 时刻，默认当前时间
        :return: 'YYYY-MM-DD'
        """
        now = now or datetime.now()
        if now.hour < self.SHIFT_MORNING:
            now = now - timedelta(days=1)
        return now.strftime('%Y-%m-%d')
    
    def _get_shift_key(self, now=None):
        """
        获取唯一标识一个班次的键
        :param now: 时刻，默认当前时间
        :return: (业务日期, 班次)，如 ('2026-09-09', '晚班')
        """
        now = now or datetime.now()
        return (self._get_business_date(now), self._get_current_shift(now))
    
    def start(self):
        """启动定时结算"""
        if self._running:
            return
        
        self._running = True
        
        # 以启动时刻重新对齐班次：构造与启动之间可能已跨越换班点，
        # 否则 _load_existing_shift_data 会按错误的班次去Excel里恢复数据
        self.current_date, self.current_shift = self._get_shift_key()
        self._active_shift_key = (self.current_date, self.current_shift)
        
        self._load_existing_shift_data()
        
        self._timer_thread = threading.Thread(target=self._timer_loop, daemon=True)
        self._timer_thread.start()
        LOGGER.info(
            f"数据统计定时器已启动 | 当前班次: {self.current_date} {self.current_shift}"
        )
    
    def stop(self):
        """停止定时结算"""
        self._running = False
        # 停止前执行一次结算
        self.settle_current_shift()
        LOGGER.info("数据统计定时器已停止")
    
    def _timer_loop(self):
        """定时检查循环"""
        while self._running:
            try:
                self._check_shift_change()
                time.sleep(self.CHECK_INTERVAL_SECONDS)
            except Exception as e:
                LOGGER.error(f"定时器循环异常: {e}", exc_info=True)
                time.sleep(60)
    
    def _check_shift_change(self):
        """
        检测班次切换并结算上一班次
        
        以 (业务日期, 班次) 作为班次键，键变化即说明已换班。
        不用"切换后N分钟"的时间窗口判断：窗口一旦被错过（系统休眠、时钟跳变、
        程序在换班后才启动）就永久漏结算；按键比较则会在下一次轮询自动补上。
        
        结算失败时不推进班次键，数据继续按旧班次累积并等待重试。
        """
        key = self._get_shift_key()
        if key == self._active_shift_key:
            return
        
        # 失败重试节流：同一分钟内只尝试一次，避免Excel被占用时刷日志
        attempt_minute = datetime.now().strftime('%Y-%m-%d %H:%M')
        if self._last_settle_attempt == attempt_minute:
            return
        self._last_settle_attempt = attempt_minute
        
        old_date, old_shift = self._active_shift_key
        LOGGER.info(f"检测到班次切换: {old_date} {old_shift} -> {key[0]} {key[1]}, 执行结算...")
        
        if self.settle_current_shift():
            self.current_date, self.current_shift = key
            self._active_shift_key = key
            self.last_settle_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        else:
            LOGGER.error(
                f"班次结算失败，数据仍按 {old_date} {old_shift} 累积，将在下一轮重试"
            )
    
    def record_stats(self, site_index, total, correct, error):
        """
        记录站点统计数据（由BaseSiteProcessor调用）
        
        接收处理器的绝对值直接覆盖，不再做累加。
        处理器是数据的唯一权威来源，DataStatsManager只是镜像缓存。
        
        :param site_index: 站点索引 (1-4)
        :param total: 总作业数（绝对值）
        :param correct: 正确数（绝对值）
        :param error: 错误数（绝对值）
        """
        with self._lock:
            key = f'site_{site_index}'
            self.current_shift_stats[key] = {'total': total, 'correct': correct, 'error': error}
    
    def reset_site_stats(self, site_index):
        """重置指定站点的当前班次统计"""
        with self._lock:
            key = f'site_{site_index}'
            if key in self.current_shift_stats:
                del self.current_shift_stats[key]
    
    def get_site_current_stats(self, site_index):
        """
        获取指定站点在当前班次的统计数据
        供 BaseSiteProcessor 启动时恢复历史统计
        
        :param site_index: 站点索引 (1-4)
        :return: {'total': int, 'correct': int, 'error': int} 或 None
        """
        with self._lock:
            key = f'site_{site_index}'
            if key in self.current_shift_stats:
                stats = self.current_shift_stats[key]
                return {
                    'total': stats['total'],
                    'correct': stats['correct'],
                    'error': stats['error']
                }
            return None
    
    def read_site_stats_from_excel(self, site_index):
        """
        直接从Excel文件读取指定站点在当前班次的统计数据
        不受内存缓存影响，读取后同步更新内存缓存
        
        :param site_index: 站点索引 (1-4)
        :return: {'total': int, 'correct': int, 'error': int} 或 None
        """
        if not os.path.exists(self.excel_file):
            return None
        
        try:
            import openpyxl
            try:
                wb = openpyxl.load_workbook(self.excel_file, data_only=True)
            except Exception as e:
                LOGGER.warning(f"Excel文件损坏，无法加载已有数据: {e}")
                return
            
            sheet_name = self.site_sheet_names.get(site_index)
            if not sheet_name or sheet_name not in wb.sheetnames:
                wb.close()
                return None
            
            ws = wb[sheet_name]
            date_str = self.current_date
            shift = self.current_shift
            
            for row in range(ws.max_row, 1, -1):
                row_date = str(ws.cell(row=row, column=1).value or '')
                row_shift = str(ws.cell(row=row, column=2).value or '')
                
                if row_date == date_str and row_shift == shift:
                    total = int(ws.cell(row=row, column=3).value or 0)
                    correct = int(ws.cell(row=row, column=4).value or 0)
                    error = int(ws.cell(row=row, column=5).value or 0)
                    wb.close()
                    
                    with self._lock:
                        key = f'site_{site_index}'
                        self.current_shift_stats[key] = {
                            'total': total, 'correct': correct, 'error': error
                        }
                    
                    LOGGER.debug(
                        f"从Excel读取站点{site_index}数据: 总计{total} 正确{correct} 错误{error}"
                    )
                    return {'total': total, 'correct': correct, 'error': error}
            
            wb.close()
            return None
            
        except ImportError:
            LOGGER.warning("openpyxl未安装，无法从Excel读取数据")
            return None
        except Exception as e:
            LOGGER.warning(f"从Excel读取站点{site_index}数据失败: {e}")
            return None
    
    def _load_existing_shift_data(self):
        """
        从Excel加载当前班次已有的数据
        
        如果今天这个班次已有结算过的记录（例如关闭软件又重新打开），
        则读回数据填充到 current_shift_stats，实现跨重启的数据延续。
        """
        if not os.path.exists(self.excel_file):
            LOGGER.info("Excel文件不存在，跳过加载已有数据")
            return
        
        try:
            import openpyxl
            try:
                wb = openpyxl.load_workbook(self.excel_file, data_only=True)
            except Exception as e:
                LOGGER.warning(f"Excel文件损坏，无法加载已有数据: {e}")
                return
            
            date_str = self.current_date
            shift = self.current_shift
            loaded_count = 0
            
            for site_index, sheet_name in self.site_sheet_names.items():
                if sheet_name not in wb.sheetnames:
                    continue
                
                ws = wb[sheet_name]
                
                for row in range(ws.max_row, 1, -1):
                    row_date = str(ws.cell(row=row, column=1).value or '')
                    row_shift = str(ws.cell(row=row, column=2).value or '')
                    
                    if row_date == date_str and row_shift == shift:
                        total = int(ws.cell(row=row, column=3).value or 0)
                        correct = int(ws.cell(row=row, column=4).value or 0)
                        error = int(ws.cell(row=row, column=5).value or 0)
                        
                        key = f'site_{site_index}'
                        self.current_shift_stats[key] = {
                            'total': total, 'correct': correct, 'error': error
                        }
                        loaded_count += 1
                        LOGGER.info(
                            f"从Excel恢复 [{sheet_name}] {date_str} {shift} | "
                            f"作业:{total} 正确:{correct} 失败:{error}"
                        )
                        break
            
            wb.close()
            LOGGER.info(f"已有数据加载完成，共恢复 {loaded_count} 个站点数据")
            
        except ImportError:
            LOGGER.warning("openpyxl未安装，无法加载已有数据")
        except Exception as e:
            LOGGER.warning(f"加载已有数据失败（不影响正常运行）: {e}")
    
    def settle_current_shift(self):
        """
        结算当前班次数据并写入Excel
        
        写入成功后清空内存缓存，并通知所有处理器归零计数器。
        即使本班次没有任何数据也会发出通知——换班时实时页面必须清零，
        否则之前恢复/累积的数字会一直挂在页面上。
        
        :return: 是否成功（失败时数据保留在内存中等待重试）
        """
        date_str = self.current_date
        shift = self.current_shift
        
        with self._file_lock:
            with self._lock:
                stats = dict(self.current_shift_stats)
                if stats and not self._write_shift_rows(stats, date_str, shift):
                    return False
                self.current_shift_stats.clear()
        
        if stats:
            LOGGER.info(
                f"班次结算完成! 共写入 {len(stats)} 个站点数据 -> {self.excel_file}，"
                f"已通知处理器重置计数器"
            )
        else:
            LOGGER.info("当前班次无数据需要结算，仅通知处理器重置计数器")
        
        # 通知放在锁外：回调可能反向读取本管理器（如 read_excel_stats 需要 _lock）
        SiteDataRecorder._notify_settlement()
        return True
    
    def _open_workbook_for_write(self, openpyxl):
        """打开Excel用于写入；文件不存在或已损坏则新建（含全部站点Sheet）"""
        if os.path.exists(self.excel_file):
            try:
                return openpyxl.load_workbook(self.excel_file)
            except Exception as e:
                LOGGER.warning(f"Excel文件损坏，将重建: {e}")
        
        wb = openpyxl.Workbook()
        if 'Sheet' in wb.sheetnames:
            del wb['Sheet']
        for site_index in sorted(self.site_sheet_names):
            self._create_site_sheet(wb, self.site_sheet_names[site_index])
        return wb
    
    def _write_shift_rows(self, stats, date_str, shift):
        """
        将各站点统计写入Excel：同日期+班次已有行则覆盖，否则追加
        
        调用方需持有 _file_lock 与 _lock。
        
        :param stats: {'site_N': {'total': int, 'correct': int, 'error': int}}
        :param date_str: 业务日期 'YYYY-MM-DD'
        :param shift: '白班' / '晚班'
        :return: 是否成功
        """
        try:
            import openpyxl
            from openpyxl.styles import Font, Alignment
        except ImportError:
            LOGGER.error("openpyxl未安装，请运行: pip install openpyxl")
            return False
        
        wb = None
        try:
            wb = self._open_workbook_for_write(openpyxl)
            
            for site_key, site_stats in stats.items():
                site_index = int(site_key.split('_')[1])
                sheet_name = self.site_sheet_names.get(site_index, f'Site{site_index}')
                
                if sheet_name in wb.sheetnames:
                    ws = wb[sheet_name]
                else:
                    ws = self._create_site_sheet(wb, sheet_name)
                
                # 查找是否已有该日期+班次的行（覆盖模式）
                target_row = None
                for row in range(2, ws.max_row + 1):
                    row_date = str(ws.cell(row=row, column=1).value or '')
                    row_shift = str(ws.cell(row=row, column=2).value or '')
                    if row_date == date_str and row_shift == shift:
                        target_row = row
                        break
                
                if target_row is None:
                    target_row = ws.max_row + 1
                    LOGGER.debug(f"[{sheet_name}] 新增行 {target_row}")
                else:
                    LOGGER.debug(f"[{sheet_name}] 覆盖行 {target_row}")
                
                total = site_stats['total']
                correct = site_stats['correct']
                error = site_stats['error']
                ng_rate = (error / total * 100) if total > 0 else 0
                
                row_data = [date_str, shift, total, correct, error, round(ng_rate, 2)]
                for col_idx, value in enumerate(row_data, 1):
                    cell = ws.cell(row=target_row, column=col_idx, value=value)
                    cell.alignment = Alignment(horizontal='center')
                    
                    # NG率标红
                    if col_idx == 6 and ng_rate > 5:
                        cell.font = Font(color='FF0000')
                
                LOGGER.info(
                    f"写入 [{sheet_name}] | {date_str} {shift} | "
                    f"作业:{total} 正确:{correct} 失败:{error} NG率:{ng_rate:.1f}%"
                )
            
            wb.save(self.excel_file)
            return True
            
        except PermissionError:
            LOGGER.error(
                f"Excel文件被占用，写入失败（请关闭 {os.path.basename(self.excel_file)} 后重试）: "
                f"{self.excel_file}"
            )
            return False
        except Exception as e:
            LOGGER.error(f"结算数据失败: {e}", exc_info=True)
            return False
        finally:
            if wb is not None:
                wb.close()
    
    def get_all_data(self):
        """
        获取所有站点的所有历史数据
        :return: dict {sheet_name: [{'日期':..., '白晚班':..., ...}, ...]}
        """
        result = {}
        
        if not os.path.exists(self.excel_file):
            return result
        
        with self._file_lock:
            try:
                import openpyxl
                try:
                    wb = openpyxl.load_workbook(self.excel_file, read_only=True, data_only=True)
                except Exception as e:
                    LOGGER.error(f"读取Excel失败: {e}")
                    return result
                
                for sheet_name in wb.sheetnames:
                    ws = wb[sheet_name]
                    data = []
                    headers = []
                    
                    for row_idx, row in enumerate(ws.iter_rows(values_only=True)):
                        if row_idx == 0:
                            headers = list(row) if row else []
                            continue
                        
                        if row and any(cell is not None for cell in row):
                            row_dict = {}
                            for col_idx, value in enumerate(row):
                                if col_idx < len(headers):
                                    row_dict[headers[col_idx]] = value
                                else:
                                    row_dict[f'col_{col_idx}'] = value
                            data.append(row_dict)
                    
                    if data:
                        result[sheet_name] = data
                
                wb.close()
                
            except ImportError:
                LOGGER.error("openpyxl未安装")
            except Exception as e:
                LOGGER.error(f"读取Excel失败: {e}", exc_info=True)
        
        return result
    
    def get_site_data(self, site_index):
        """
        获取指定站点的历史数据
        :param site_index: 站点索引 (1-4)
        :return: list[dict]
        """
        sheet_name = self.site_sheet_names.get(site_index, f'Site{site_index}')
        all_data = self.get_all_data()
        return all_data.get(sheet_name, [])
    
    def get_summary_by_date_range(self, start_date=None, end_date=None):
        """
        按日期范围汇总数据
        :param start_date: 开始日期 (YYYY-MM-DD)，默认最近7天
        :param end_date: 结束日期 (YYYY-MM-DD)，默认今天
        :return: dict {date: {shift: {site_name: {...}}}}
        """
        from datetime import timedelta
        
        if end_date is None:
            end_date = datetime.now().strftime('%Y-%m-%d')
        if start_date is None:
            start_date = (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d')
        
        all_data = self.get_all_data()
        summary = {}
        
        for sheet_name, records in all_data.items():
            for record in records:
                record_date = str(record.get('日期', ''))
                if not (start_date <= record_date <= end_date):
                    continue
                
                shift = record.get('白晚班', '')
                
                if record_date not in summary:
                    summary[record_date] = {}
                if shift not in summary[record_date]:
                    summary[record_date][shift] = {}
                
                summary[record_date][shift][sheet_name] = {
                    '作业数量': record.get('作业数量', 0),
                    '正确数量': record.get('正确数量', 0),
                    '失败数量': record.get('失败数量', 0),
                    'NG率': record.get('NG率', 0),
                }
        
        return summary
    
    def get_shift_stats(self, start_date=None, end_date=None, site_indices=None, group='day'):
        """
        按时间维度聚合白晚班统计数据（供前端图表使用）
        
        :param start_date: 开始日期
        :param end_date: 结束日期
        :param site_indices: 站点索引列表 [1,2,3,4]，None表示所有站点
        :param group: 聚合维度 'day'|'week'|'month'
        :return: {
            'periods': ['2026-05-01', ...],  # 按日/周/月标签
            'dayShift': {'total': [...], 'correct': [...], 'error': [...], 'ngRate': [...]},
            'nightShift': {...},
            'sites': [{'id': 1, 'name': '...'}, ...]
        }
        """
        from datetime import timedelta
        from collections import defaultdict
        
        if end_date is None:
            end_date = datetime.now().strftime('%Y-%m-%d')
        if start_date is None:
            start_date = (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d')
        
        all_data = self.get_all_data()
        
        if site_indices is None:
            site_indices = sorted(self.site_sheet_names.keys()) if self.site_sheet_names else [1]
        
        site_prefixes = [f'站点{idx}_' for idx in site_indices]

        def _sheet_matches(sheet_name):
            return any(sheet_name.startswith(prefix) for prefix in site_prefixes)
        
        # 原始数据收集: {(period_key, shift): {'total': 0, 'correct': 0, 'error': 0}}
        raw_periods = defaultdict(lambda: {'total': 0, 'correct': 0, 'error': 0})
        
        for sheet_name, records in all_data.items():
            if not _sheet_matches(sheet_name):
                continue
            for record in records:
                record_date = str(record.get('日期', ''))
                if not (start_date <= record_date <= end_date):
                    continue
                
                shift = str(record.get('白晚班', ''))
                total = int(record.get('作业数量', 0) or 0)
                correct = int(record.get('正确数量', 0) or 0)
                error = int(record.get('失败数量', 0) or 0)
                
                if group == 'day':
                    period_key = record_date
                elif group == 'week':
                    dt = datetime.strptime(record_date, '%Y-%m-%d')
                    week_start = dt - timedelta(days=dt.weekday())
                    period_key = week_start.strftime('%Y-%m-%d')
                elif group == 'month':
                    period_key = record_date[:7]
                else:
                    period_key = record_date
                
                key = (period_key, shift)
                raw_periods[key]['total'] += total
                raw_periods[key]['correct'] += correct
                raw_periods[key]['error'] += error
        
        # 收集所有周期键
        all_period_keys = sorted(set(k[0] for k in raw_periods.keys()))
        
        # 格式化周期标签
        if group == 'day':
            period_labels = all_period_keys
        elif group == 'week':
            period_labels = [f"{k}周" for k in all_period_keys]
        elif group == 'month':
            period_labels = all_period_keys
        else:
            period_labels = all_period_keys
        
        # 构建输出
        def build_shift_data(shift_name):
            result = {'total': [], 'correct': [], 'error': [], 'ngRate': []}
            for pk in all_period_keys:
                stats = raw_periods.get((pk, shift_name), {'total': 0, 'correct': 0, 'error': 0})
                t = stats['total']
                c = stats['correct']
                e = stats['error']
                result['total'].append(t)
                result['correct'].append(c)
                result['error'].append(e)
                result['ngRate'].append(round(e / t * 100, 2) if t > 0 else 0)
            return result
        
        return {
            'periods': period_labels,
            'dayShift': build_shift_data('白班'),
            'nightShift': build_shift_data('晚班'),
            'sites': [{'id': i, 'name': self.site_sheet_names.get(i, f'站点{i}')} for i in site_indices],
            'group': group
        }
    
    def get_site_list_from_excel(self):
        """
        从Excel文件中动态读取站点列表
        
        :return: [{'id': int, 'name': str, 'sheetName': str}, ...]
        """
        result = []
        
        if not os.path.exists(self.excel_file):
            LOGGER.debug("Excel文件不存在，返回空站点列表")
            return result
        
        try:
            import openpyxl
            wb = openpyxl.load_workbook(self.excel_file, read_only=True)
            
            for sheet_name in wb.sheetnames:
                site_id = None
                for idx, (key, name) in enumerate(self.site_sheet_names.items()):
                    if name == sheet_name:
                        site_id = idx
                        break
                
                if site_id is None and sheet_name.startswith('站点'):
                    parts = sheet_name.split('_')
                    try:
                        site_id = int(parts[0].replace('站点', ''))
                    except (ValueError, IndexError):
                        site_id = len(result) + 1
                
                result.append({
                    'id': site_id or len(result) + 1,
                    'name': sheet_name,
                    'sheetName': sheet_name
                })
            
            wb.close()
            result.sort(key=lambda x: x['id'])
            
        except ImportError:
            LOGGER.warning("openpyxl未安装，无法读取站点列表")
        except Exception as e:
            LOGGER.error(f"读取Excel站点列表失败: {e}")
        
        return result
    
    def get_single_sheet_stats(self, sheet_name, start_date=None, end_date=None, group='day'):
        """
        获取指定sheet的白晚班统计数据（单独站点查看模式）
        
        :param sheet_name: Excel中的sheet名称（如"站点1_63"）
        :param start_date: 开始日期
        :param end_date: 结束日期
        :param group: 聚合维度 'day'|'week'|'month'
        :return: {periods, dayShift, nightShift}
        """
        from datetime import timedelta
        from collections import defaultdict
        
        if end_date is None:
            end_date = datetime.now().strftime('%Y-%m-%d')
        if start_date is None:
            start_date = (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d')
        
        all_data = self.get_all_data()
        
        if sheet_name not in all_data:
            return {
                'periods': [],
                'dayShift': {'total': [], 'correct': [], 'error': [], 'ngRate': []},
                'nightShift': {'total': [], 'correct': [], 'error': [], 'ngRate': []}
            }
        
        records = all_data[sheet_name]
        raw_periods = defaultdict(lambda: {'total': 0, 'correct': 0, 'error': 0})
        
        for record in records:
            record_date = str(record.get('日期', ''))
            if not (start_date <= record_date <= end_date):
                continue
            
            shift = str(record.get('白晚班', ''))
            total = int(record.get('作业数量', 0) or 0)
            correct = int(record.get('正确数量', 0) or 0)
            error = int(record.get('失败数量', 0) or 0)
            
            if group == 'day':
                period_key = record_date
            elif group == 'week':
                dt = datetime.strptime(record_date, '%Y-%m-%d')
                week_start = dt - timedelta(days=dt.weekday())
                period_key = week_start.strftime('%Y-%m-%d')
            elif group == 'month':
                period_key = record_date[:7]
            else:
                period_key = record_date
            
            key = (period_key, shift)
            raw_periods[key]['total'] += total
            raw_periods[key]['correct'] += correct
            raw_periods[key]['error'] += error
        
        all_period_keys = sorted(set(k[0] for k in raw_periods.keys()))
        
        if group == 'day':
            period_labels = all_period_keys
        elif group == 'week':
            period_labels = [f"{k}周" for k in all_period_keys]
        else:
            period_labels = all_period_keys
        
        def build_shift_data(shift_name):
            result = {'total': [], 'correct': [], 'error': [], 'ngRate': []}
            for pk in all_period_keys:
                stats = raw_periods.get((pk, shift_name), {'total': 0, 'correct': 0, 'error': 0})
                t = stats['total']
                c = stats['correct']
                e = stats['error']
                result['total'].append(t)
                result['correct'].append(c)
                result['error'].append(e)
                result['ngRate'].append(round(e / t * 100, 2) if t > 0 else 0)
            return result
        
        return {
            'periods': period_labels,
            'dayShift': build_shift_data('白班'),
            'nightShift': build_shift_data('晚班')
        }
    
    def force_settle_now(self):
        """手动强制结算当前班次"""
        result = self.settle_current_shift()
        if result:
            self.current_date, self.current_shift = self._get_shift_key()
            self._active_shift_key = (self.current_date, self.current_shift)
            self.last_settle_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        return result

    def get_drilldown_data(self, period, shift=None, site_index=None):
        """
        数据钻取：获取指定时间段/班次/站点的详细数据
        
        :param period: 时间段键（日期/周/月）
        :param shift: 班次过滤（'白班'/'晚班'/None=全部）
        :param site_index: 站点索引（None=全部站点）
        :return: {'records': [...], 'summary': {...}}
        """
        all_data = self.get_all_data()
        records = []
        
        site_prefix = None
        if site_index is not None:
            site_prefix = f'站点{site_index}_'
        
        for sheet_name, sheet_records in all_data.items():
            if site_prefix and not sheet_name.startswith(site_prefix):
                continue
            for record in sheet_records:
                record_date = str(record.get('日期', ''))
                record_shift = str(record.get('白晚班', ''))
                
                if record_date != period and not record_date.startswith(period):
                    continue
                if shift and record_shift != shift:
                    continue
                
                records.append({
                    'siteName': sheet_name,
                    'date': record_date,
                    'shift': record_shift,
                    'total': int(record.get('作业数量', 0) or 0),
                    'correct': int(record.get('正确数量', 0) or 0),
                    'error': int(record.get('失败数量', 0) or 0),
                    'ngRate': float(record.get('NG率', 0) or 0),
                })
        
        total = sum(r['total'] for r in records)
        correct = sum(r['correct'] for r in records)
        error = sum(r['error'] for r in records)
        
        return {
            'records': records,
            'summary': {
                'total': total,
                'correct': correct,
                'error': error,
                'ngRate': round(error / total * 100, 2) if total > 0 else 0,
                'recordCount': len(records)
            }
        }

    def get_trend_analysis(self, start_date=None, end_date=None, site_indices=None, window=7):
        """
        趋势分析：计算移动平均、环比变化、异常检测
        
        :param start_date: 开始日期
        :param end_date: 结束日期
        :param site_indices: 站点索引列表
        :param window: 移动平均窗口大小
        :return: 趋势分析数据
        """
        from collections import defaultdict
        
        if end_date is None:
            end_date = datetime.now().strftime('%Y-%m-%d')
        if start_date is None:
            start_date = (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d')
        
        all_data = self.get_all_data()
        
        if site_indices is None:
            site_indices = sorted(self.site_sheet_names.keys()) if self.site_sheet_names else [1]
        
        site_prefixes = [f'站点{idx}_' for idx in site_indices]

        def _sheet_matches(sheet_name):
            return any(sheet_name.startswith(prefix) for prefix in site_prefixes)
        
        daily_stats = defaultdict(lambda: {'total': 0, 'correct': 0, 'error': 0})
        
        for sheet_name, records in all_data.items():
            if not _sheet_matches(sheet_name):
                continue
            for record in records:
                record_date = str(record.get('日期', ''))
                if not (start_date <= record_date <= end_date):
                    continue
                daily_stats[record_date]['total'] += int(record.get('作业数量', 0) or 0)
                daily_stats[record_date]['correct'] += int(record.get('正确数量', 0) or 0)
                daily_stats[record_date]['error'] += int(record.get('失败数量', 0) or 0)
        
        dates = sorted(daily_stats.keys())
        ng_rates = []
        for d in dates:
            s = daily_stats[d]
            ng_rates.append(round(s['error'] / s['total'] * 100, 2) if s['total'] > 0 else 0)
        
        ma = []
        for i in range(len(ng_rates)):
            start_idx = max(0, i - window + 1)
            window_vals = ng_rates[start_idx:i + 1]
            ma.append(round(sum(window_vals) / len(window_vals), 2))
        
        mom_change = [0]
        for i in range(1, len(ng_rates)):
            if ng_rates[i - 1] > 0:
                mom_change.append(round((ng_rates[i] - ng_rates[i - 1]) / ng_rates[i - 1] * 100, 2))
            else:
                mom_change.append(0)
        
        mean_ng = sum(ng_rates) / len(ng_rates) if ng_rates else 0
        std_ng = (sum((x - mean_ng) ** 2 for x in ng_rates) / len(ng_rates)) ** 0.5 if len(ng_rates) > 1 else 0
        upper_limit = round(mean_ng + 2 * std_ng, 2)
        lower_limit = round(max(0, mean_ng - 2 * std_ng), 2)
        anomalies = []
        for i, (d, ng) in enumerate(zip(dates, ng_rates)):
            if ng > upper_limit or ng < lower_limit:
                anomalies.append({'date': d, 'ngRate': ng, 'type': 'high' if ng > upper_limit else 'low'})
        
        return {
            'dates': dates,
            'ngRates': ng_rates,
            'movingAverage': ma,
            'momChange': mom_change,
            'upperLimit': upper_limit,
            'lowerLimit': lower_limit,
            'meanNg': round(mean_ng, 2),
            'anomalies': anomalies,
            'window': window
        }

    def get_site_comparison(self, start_date=None, end_date=None):
        """
        站点对比分析：各站点的NG率、作业量对比
        
        :return: 站点对比数据
        """
        if end_date is None:
            end_date = datetime.now().strftime('%Y-%m-%d')
        if start_date is None:
            start_date = (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d')
        
        all_data = self.get_all_data()
        sites = []
        
        for sheet_name, records in all_data.items():
            site_total = 0
            site_correct = 0
            site_error = 0
            daily_ng = {}
            
            for record in records:
                record_date = str(record.get('日期', ''))
                if not (start_date <= record_date <= end_date):
                    continue
                
                t = int(record.get('作业数量', 0) or 0)
                c = int(record.get('正确数量', 0) or 0)
                e = int(record.get('失败数量', 0) or 0)
                site_total += t
                site_correct += c
                site_error += e
                
                if record_date not in daily_ng:
                    daily_ng[record_date] = {'total': 0, 'error': 0}
                daily_ng[record_date]['total'] += t
                daily_ng[record_date]['error'] += e
            
            if site_total > 0:
                ng_by_day = []
                for d in sorted(daily_ng.keys()):
                    ds = daily_ng[d]
                    ng_by_day.append(round(ds['error'] / ds['total'] * 100, 2) if ds['total'] > 0 else 0)
                
                sites.append({
                    'name': sheet_name,
                    'total': site_total,
                    'correct': site_correct,
                    'error': site_error,
                    'ngRate': round(site_error / site_total * 100, 2),
                    'dailyNgRates': ng_by_day,
                    'dailyDates': sorted(daily_ng.keys())
                })
        
        sites.sort(key=lambda x: x['ngRate'])
        return {'sites': sites, 'startDate': start_date, 'endDate': end_date}


class SiteDataRecorder:
    """
    站点数据记录器（供BaseSiteProcessor使用）
    作为中间层，将处理器与DataStatsManager解耦
    """
    
    _instance = None
    _manager = None
    _settlement_callbacks = []
    
    @classmethod
    def init(cls, manager):
        """初始化记录器"""
        cls._manager = manager
        LOGGER.info("SiteDataRecorder 已初始化")
    
    @classmethod
    def record(cls, site_index, total, correct, error):
        """记录统计数据"""
        if cls._manager:
            cls._manager.record_stats(site_index, total, correct, error)
    
    @classmethod
    def get_stats(cls, site_index):
        """
        获取指定站点当前班次的统计数据
        供 BaseSiteProcessor 启动时恢复历史统计
        
        :param site_index: 站点索引 (1-4)
        :return: {'total': int, 'correct': int, 'error': int} 或 None
        """
        if cls._manager:
            return cls._manager.get_site_current_stats(site_index)
        return None
    
    @classmethod
    def read_excel_stats(cls, site_index):
        """
        从Excel文件直接读取指定站点的当前班次统计数据
        不受内存缓存影响——用于站点切换和重置时刷新统计栏
        
        :param site_index: 站点索引 (1-4)
        :return: {'total': int, 'correct': int, 'error': int} 或 None
        """
        if cls._manager:
            return cls._manager.read_site_stats_from_excel(site_index)
        return None
    
    @classmethod
    def settle(cls):
        """触发结算"""
        if cls._manager:
            return cls._manager.settle_current_shift()
        return False
    
    @classmethod
    def register_settlement_callback(cls, callback):
        """
        注册班次结算完成后的回调函数
        
        :param callback: 回调函数，签名为 callback()
        """
        if callback not in cls._settlement_callbacks:
            cls._settlement_callbacks.append(callback)
            LOGGER.debug(f"已注册结算回调: {callback.__self__.__class__.__name__ if hasattr(callback, '__self__') else callback}")
    
    @classmethod
    def unregister_settlement_callback(cls, callback):
        """
        取消注册班次结算回调
        
        :param callback: 之前注册的回调函数
        """
        if callback in cls._settlement_callbacks:
            cls._settlement_callbacks.remove(callback)
            LOGGER.debug(f"已取消注册结算回调")
    
    @classmethod
    def _notify_settlement(cls):
        """
        通知所有注册的回调：班次结算已完成
        由 DataStatsManager.settle_current_shift() 在清空缓存后调用
        """
        LOGGER.info(f"通知 {len(cls._settlement_callbacks)} 个处理器：班次结算已完成，重置计数器")
        for callback in cls._settlement_callbacks:
            try:
                callback()
            except Exception as e:
                LOGGER.error(f"结算回调执行失败: {e}", exc_info=True)
