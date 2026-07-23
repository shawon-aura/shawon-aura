"""
AI Software House
Enterprise Project Execution Engine

Compatible With
- automation_manager.py
- orchestrator.py
- workflow.py

Python 3.12
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


# ==========================================================
# EXECUTION STATUS
# ==========================================================


class ExecutionStatus(Enum):
    CREATED = "created"
    READY = "ready"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"


# ==========================================================
# TASK STATUS
# ==========================================================


class TaskStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"


# ==========================================================
# EXECUTION TASK
# ==========================================================


@dataclass(slots=True)
class ExecutionTask:
    task_id: str
    name: str
    department: str
    priority: str = "medium"
    status: TaskStatus = TaskStatus.PENDING
    output: Any = None
    error: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


# ==========================================================
# EXECUTION CONTEXT
# ==========================================================


@dataclass(slots=True)
class ExecutionContext:
    project_id: str
    project_name: str
    workflow: Any
    status: ExecutionStatus = ExecutionStatus.CREATED
    tasks: list[ExecutionTask] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    started_at: datetime | None = None
    finished_at: datetime | None = None

    def start(self):
        self.status = ExecutionStatus.RUNNING
        self.started_at = datetime.now(timezone.utc)

    def complete(self):
        self.status = ExecutionStatus.COMPLETED
        self.finished_at = datetime.now(timezone.utc)

    def fail(self, reason: str):
        self.status = ExecutionStatus.FAILED
        self.metadata["reason"] = reason
        self.finished_at = datetime.now(timezone.utc)

    def progress(self) -> float:
        if not self.tasks:
            return 0.0

        completed = sum(
            1 for task in self.tasks if task.status == TaskStatus.SUCCESS
        )

        return round(completed * 100 / len(self.tasks), 2)


# ==========================================================
# REGISTRY
# ==========================================================

from src.core.registry import get_registry


# ==========================================================
# CREW RUNNER
# ==========================================================


class CrewRunner:
    """
    Execute department crew.
    """

    def __init__(self):
        self.registry = get_registry()

    def get_crew(self, department: str):
        return self.registry.get_department(department)

    def run(self, department: str, inputs: dict) -> dict:
        crew = self.get_crew(department)

        if crew is None:
            return {
                "success": False,
                "department": department,
                "error": f"{department} crew not registered",
            }

        try:
            result = crew.kickoff(inputs=inputs)

            return {
                "success": True,
                "department": department,
                "output": result,
            }

        except Exception as error:
            return {
                "success": False,
                "department": department,
                "error": str(error),
            }


# ==========================================================
# DEPARTMENT EXECUTOR
# ==========================================================


class DepartmentExecutor:
    def __init__(self):
        self.runner = CrewRunner()

    def execute_task(
        self,
        task: ExecutionTask,
        context: ExecutionContext,
    ) -> ExecutionTask:
        task.status = TaskStatus.RUNNING
        task.started_at = datetime.now(timezone.utc)

        result = self.runner.run(
            department=task.department,
            inputs={
                "project_id": context.project_id,
                "project_name": context.project_name,
                "task_name": task.name,
                "workflow": context.workflow,
            },
        )

        if result["success"]:
            task.status = TaskStatus.SUCCESS
            task.output = result["output"]
        else:
            task.status = TaskStatus.FAILED
            task.error = result["error"]

        task.finished_at = datetime.now(timezone.utc)

        return task

    def execute_tasks(
        self,
        tasks: list[ExecutionTask],
        context: ExecutionContext,
    ):
        for task in tasks:
            self.execute_task(task, context)

        return tasks


# ==========================================================
# WORKFLOW EXECUTOR
# ==========================================================


class WorkflowExecutor:
    def __init__(self):
        self.department_executor = DepartmentExecutor()

    def prepare_context(self, workflow) -> ExecutionContext:
        """
        Convert Workflow object or dict into ExecutionContext.
        """

        tasks = []

        # -------------------------------
        # Support Workflow Class Object
        # -------------------------------

        if hasattr(workflow, "steps"):
            items = workflow.steps

        # -------------------------------
        # Support Normal Dictionary
        # -------------------------------

        elif isinstance(workflow, dict):
            items = workflow.get("tasks", [])

        else:
            items = []

        for index, item in enumerate(items):

            # WorkflowStep Object

            if hasattr(item, "id"):
                task_id = item.id
                name = item.name
                department = item.department
                priority = getattr(item, "priority", "medium")

            # Dictionary Task

            else:
                task_id = str(item.get("id", f"task-{index}"))
                name = item.get("name", "Unnamed Task")
                department = item.get("department", "backend")
                priority = item.get("priority", "medium")

            tasks.append(
                ExecutionTask(
                    task_id=str(task_id),
                    name=name,
                    department=department,
                    priority=priority,
                )
            )

        # Project information

        if hasattr(workflow, "project_id"):
            project_id = workflow.project_id
        else:
            project_id = workflow.get("project_id", "unknown")

        if hasattr(workflow, "project_name"):
            project_name = workflow.project_name
        elif hasattr(workflow, "project"):
            project_name = workflow.project
        elif isinstance(workflow, dict):
            project_name = workflow.get("project", "Unnamed Project")
        else:
            project_name = "Unnamed Project"

        return ExecutionContext(
            project_id=str(project_id),
            project_name=project_name,
            workflow=workflow,
            tasks=tasks,
            metadata={"workflow": workflow},
        )

    # ==========================================================
    # WORKFLOW EXECUTION METHODS
    # ==========================================================

    def execute(self, workflow) -> ExecutionContext:
        context = self.prepare_context(workflow)
        context.start()

        try:
            self.department_executor.execute_tasks(
                context.tasks,
                context,
            )

            failed_tasks = [
                task
                for task in context.tasks
                if task.status == TaskStatus.FAILED
            ]

            if failed_tasks:
                context.fail("One or more tasks failed")
            else:
                context.complete()

        except Exception as error:
            context.fail(str(error))

        return context

    def execute_pending(
        self,
        context: ExecutionContext,
    ) -> ExecutionContext:
        pending_tasks = [
            task
            for task in context.tasks
            if task.status == TaskStatus.PENDING
        ]

        if pending_tasks:
            self.department_executor.execute_tasks(
                pending_tasks,
                context,
            )

        return context


# ==========================================================
# EXECUTION ERROR HANDLER
# ==========================================================


class ExecutionErrorHandler:
    def __init__(self):
        self.errors = []

    def capture(
        self,
        task: ExecutionTask,
        error: str,
    ):
        record = {
            "task_id": task.task_id,
            "task": task.name,
            "department": task.department,
            "error": error,
            "time": datetime.now(timezone.utc).isoformat(),
        }

        self.errors.append(record)

        return record

    def all(self):
        return self.errors

    def has_errors(self):
        return len(self.errors) > 0


# ==========================================================
# RETRY MANAGER
# ==========================================================


class RetryManager:
    def __init__(
        self,
        max_attempts: int = 3,
    ):
        self.max_attempts = max_attempts
        self.attempts = {}

    def can_retry(
        self,
        task_id: str,
    ) -> bool:
        count = self.attempts.get(
            task_id,
            0,
        )

        return count < self.max_attempts

    def increase(
        self,
        task_id: str,
    ):
        self.attempts[task_id] = self.attempts.get(task_id, 0) + 1

    def reset(
        self,
        task_id: str,
    ):
        self.attempts.pop(
            task_id,
            None,
        )


# ==========================================================
# RECOVERY EXECUTOR
# ==========================================================


class RecoveryExecutor:
    def __init__(self):
        self.department_executor = DepartmentExecutor()
        self.retry = RetryManager()
        self.error_handler = ExecutionErrorHandler()

    def retry_failed_tasks(
        self,
        context: ExecutionContext,
    ) -> ExecutionContext:
        failed_tasks = [
            task
            for task in context.tasks
            if task.status == TaskStatus.FAILED
        ]

        for task in failed_tasks:

            if not self.retry.can_retry(task.task_id):
                continue

            self.retry.increase(task.task_id)
            task.status = TaskStatus.PENDING

            self.department_executor.execute_task(
                task,
                context,
            )

        return context

    def recover(
        self,
        context: ExecutionContext,
    ) -> ExecutionContext:
        failed_tasks = [
            task
            for task in context.tasks
            if task.status == TaskStatus.FAILED
        ]

        for task in failed_tasks:
            self.error_handler.capture(
                task,
                task.error or "Unknown error",
            )

        return self.retry_failed_tasks(context)


# ==========================================================
# EXECUTION REPORTER
# ==========================================================


class ExecutionReporter:
    def generate(
        self,
        context: ExecutionContext,
    ) -> dict:
        successful = [
            task
            for task in context.tasks
            if task.status == TaskStatus.SUCCESS
        ]

        failed = [
            task
            for task in context.tasks
            if task.status == TaskStatus.FAILED
        ]

        return {
            "project_id": context.project_id,
            "project_name": context.project_name,
            "status": context.status.value,
            "progress": context.progress(),
            "total_tasks": len(context.tasks),
            "completed_tasks": len(successful),
            "failed_tasks": len(failed),
            "tasks": [
                {
                    "id": task.task_id,
                    "name": task.name,
                    "department": task.department,
                    "status": task.status.value,
                    "error": task.error,
                }
                for task in context.tasks
            ],
            "created_at": context.created_at.isoformat(),
            "finished_at": (
                context.finished_at.isoformat()
                if context.finished_at
                else None
            ),
        }


# ==========================================================
# EXECUTION HISTORY
# ==========================================================


class ExecutionHistory:
    def __init__(self):
        self.records = []

    def add(
        self,
        report: dict,
    ):
        self.records.append(report)

    def all(self):
        return self.records

    def latest(self):
        if not self.records:
            return None

        return self.records[-1]


# ==========================================================
# EXECUTION MEMORY INTEGRATION
# ==========================================================


class ExecutionMemory:
    """
    Save execution results into AI memory.
    """

    def __init__(self):
        from src.core.memory import get_memory
        from src.core.knowledge import get_knowledge

        self.memory = get_memory()
        self.knowledge = get_knowledge()

    def save(
        self,
        report: dict,
    ):
        try:
            self.memory.set(
                category="project_execution",
                key=report["project_id"],
                value=report,
            )
        except Exception:
            pass

        try:
            self.knowledge.add(
                category="execution_history",
                title=report["project_name"],
                content=report,
                tags=[
                    "execution",
                    "project",
                    "ai_software_house",
                ],
            )
        except Exception:
            pass

        return report


# ==========================================================
# PROJECT EXECUTOR CONTROLLER
# ==========================================================


class ProjectExecutor:
    """
    Main execution controller.

    Flow:

    Workflow
        |
        ▼
    Execute
        |
        ▼
    Recovery
        |
        ▼
    Report
        |
        ▼
    Memory
    """

    def __init__(self):
        self.workflow_executor = WorkflowExecutor()
        self.recovery = RecoveryExecutor()
        self.reporter = ExecutionReporter()
        self.history = ExecutionHistory()
        self.memory = ExecutionMemory()

    def execute_project(
        self,
        workflow,
    ) -> dict:
        context = self.workflow_executor.execute(workflow)

        if context.status == ExecutionStatus.FAILED:
            context = self.recovery.recover(context)

        report = self.reporter.generate(context)

        self.history.add(report)

        self.memory.save(report)

        return report

    def resume_project(
        self,
        context: ExecutionContext,
    ) -> dict:
        context = self.workflow_executor.execute_pending(context)

        report = self.reporter.generate(context)

        return report

    def get_history(self):
        return self.history.all()

    def latest_report(self):
        return self.history.latest()

    def status(self):
        return {
            "engine": "Project Executor",
            "status": "ready",
            "history": len(self.history.records),
        }


# ==========================================================
# WORKFLOW COMPATIBILITY LAYER
# ==========================================================


class WorkflowAdapter:
    """
    Normalize workflow objects.

    Supports:
    - src.core.workflow.Workflow
    - dictionary workflow
    """

    @staticmethod
    def get_project_id(workflow):
        if isinstance(workflow, dict):
            return str(workflow.get("project_id", "unknown"))

        return str(getattr(workflow, "project_id", "unknown"))

    @staticmethod
    def get_steps(workflow):
        if isinstance(workflow, dict):
            return workflow.get("tasks", [])

        return getattr(workflow, "steps", [])

    @staticmethod
    def validate(workflow):
        if workflow is None:
            return False

        if isinstance(workflow, dict):
            return True

        return hasattr(workflow, "steps")


# ==========================================================
# EXECUTION SERVICE
# ==========================================================


class ExecutionService:
    """
    High level execution API.
    """

    def __init__(self):
        self.executor = get_project_executor()

    def run(
        self,
        workflow,
    ):
        if not WorkflowAdapter.validate(workflow):
            raise ValueError("Invalid workflow object")

        return self.executor.execute_project(workflow)

    def history(self):
        return self.executor.get_history()

    def latest(self):
        return self.executor.latest_report()

    def status(self):
        return self.executor.status()


# ==========================================================
# SINGLETON INSTANCE
# ==========================================================

_project_executor_instance: ProjectExecutor | None = None


def get_project_executor() -> ProjectExecutor:
    """
    Return global ProjectExecutor instance.
    """

    global _project_executor_instance

    if _project_executor_instance is None:
        _project_executor_instance = ProjectExecutor()

    return _project_executor_instance


# ==========================================================
# EXECUTION SERVICE SINGLETON
# ==========================================================

_execution_service_instance: ExecutionService | None = None


def get_execution_service() -> ExecutionService:
    """
    Return global ExecutionService.
    """

    global _execution_service_instance

    if _execution_service_instance is None:
        _execution_service_instance = ExecutionService()

    return _execution_service_instance


# ==========================================================
# MODULE STATUS
# ==========================================================


def executor_status():
    executor = get_project_executor()

    return executor.status()


# ==========================================================
# FINAL COMPATIBILITY CHECK
# ==========================================================


def validate_executor_environment():
    checks = {
        "project_executor": True,
        "workflow_engine": False,
        "registry": False,
        "memory": False,
        "knowledge": False,
    }

    try:
        from src.core.workflow import Workflow

        checks["workflow_engine"] = True

    except Exception:
        pass

    try:
        from src.core.registry import get_registry

        get_registry()

        checks["registry"] = True

    except Exception:
        pass

    try:
        from src.core.memory import get_memory

        get_memory()

        checks["memory"] = True

    except Exception:
        pass

    try:
        from src.core.knowledge import get_knowledge

        get_knowledge()

        checks["knowledge"] = True

    except Exception:
        pass

    return checks


# ==========================================================
# DEBUG INFORMATION
# ==========================================================


def executor_info():
    return {
        "name": "AI Software House Project Executor",
        "version": "2.0",
        "architecture": [
            "Workflow Executor",
            "Crew Runner",
            "Recovery Engine",
            "Execution Reporter",
            "Memory Integration",
        ],
        "status": validate_executor_environment(),
    }
