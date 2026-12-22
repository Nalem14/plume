"""A few threads for the calls that wait for the cloud. Unlike ThreadPoolExecutor's, they are never waited for when the
app quits (Python joins those: Plume stayed in memory, its window closed, until a request gave up)."""
import queue
import threading


class Pool:
    def __init__(self, workers, name):
        self._jobs = queue.SimpleQueue()
        self.open = True
        for i in range(workers):
            threading.Thread(target=self._run, daemon=True, name=f"{name}-{i}").start()

    def _run(self):
        while True:
            job = self._jobs.get()
            if job is None:
                return
            if self.open:
                job()

    def submit(self, job):
        """job() must not raise (Library._bg keeps its errors)."""
        if self.open:
            self._jobs.put(job)

    def shutdown(self):
        self.open = False
