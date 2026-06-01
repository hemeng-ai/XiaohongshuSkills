"""
调度器模块 — 定时循环执行主流程

支持：
  - 按固定间隔（小时）循环运行
  - 首次立即执行，之后按间隔等待
  - 优雅退出（Ctrl+C）
"""
import time
import sys
from datetime import datetime, timedelta


class Scheduler:
    """简易发布调度器"""

    def __init__(self, interval_hours: float = 24):
        self.interval_hours = max(0.5, interval_hours)  # 最少30分钟
        self._stop = False
        self.run_count = 0

    @property
    def interval_seconds(self) -> float:
        return self.interval_hours * 3600

    def stop(self):
        """停止调度器"""
        self._stop = True

    def run_loop(self, task_fn, once: bool = False):
        """
        循环执行任务

        Args:
            task_fn: 要执行的任务函数，返回 True=成功, False=失败
            once: 只执行一次（忽略间隔）
        """
        print(f"[调度器] 启动 — 间隔: {self.interval_hours}小时")
        print(f"[调度器] 模式: {'单次执行' if once else '循环执行'}")

        while not self._stop:
            self.run_count += 1
            start_time = datetime.now()
            print(f"\n{'=' * 60}")
            print(f"[调度器] 第 {self.run_count} 轮开始 — {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
            print(f"{'=' * 60}")

            try:
                success = task_fn()
            except Exception as e:
                print(f"[调度器] 任务异常: {e}")
                import traceback
                traceback.print_exc()
                success = False

            elapsed = (datetime.now() - start_time).total_seconds()
            print(f"[调度器] 第 {self.run_count} 轮完成 — 耗时: {elapsed:.0f}s — {'成功' if success else '失败'}")

            if once:
                print("[调度器] 单次模式，退出")
                break

            # 计算下次执行时间
            next_run = datetime.now() + timedelta(seconds=self.interval_seconds)
            print(f"[调度器] 下次执行: {next_run.strftime('%Y-%m-%d %H:%M:%S')}")
            print(f"[调度器] 等待 {self.interval_hours:.1f} 小时...")

            # 分段sleep（每秒检查一次退出信号）
            wait_seconds = int(self.interval_seconds)
            for _ in range(wait_seconds):
                if self._stop:
                    break
                time.sleep(1)

        print("[调度器] 已停止")


def scheduled_main(main_fn, interval_hours: float, once: bool = False):
    """
    包装 main 函数为调度任务

    Args:
        main_fn: 主任务函数
        interval_hours: 执行间隔（小时）
        once: 是否只执行一次
    """
    scheduler = Scheduler(interval_hours=interval_hours)

    try:
        scheduler.run_loop(main_fn, once=once)
    except KeyboardInterrupt:
        print("\n[调度器] 收到 Ctrl+C，正在停止...")
        scheduler.stop()
