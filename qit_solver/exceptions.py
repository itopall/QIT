"""Exceptions for QIT Solver."""

class QITSolverError(Exception):
    """Base exception for all QIT solver errors."""
    pass

class ProblemValidationError(QITSolverError):
    """Raised when problem definition fails validation."""
    pass

class SolutionValidationError(QITSolverError):
    """Raised when a solution fails validation."""
    pass

class SolverExecutionError(QITSolverError):
    """Raised when solver execution encounters a failure."""
    pass

class InfeasibleAllocationError(SolverExecutionError):
    """Raised when a resource allocation problem is mathematically infeasible."""
    pass


# #495, #496: classical_heuristic çözümsüzlüğü kanıtlamadan uygun atama bulamadığında iletisi bu ifadeyi
# taşır (classical_heuristic.py). HTTP alt süreci, API hata eşlemesi ve senaryo süzgeci kanıtsız
# sezgisel başarısızlığını bu tek tanımla tanır; tür InfeasibleAllocationError ise kanıt vardır.
HEURISTIC_NO_ALLOCATION_MARKER = "Classical heuristic failed to find a feasible solution"


def is_heuristic_no_allocation(exc: BaseException) -> bool:
    """Kaynak tahsisi sezgiseli uygun çözüm bulamadı; çözümsüzlük kanıtlanmadı."""
    return (isinstance(exc, SolverExecutionError) and not isinstance(exc, InfeasibleAllocationError)
            and HEURISTIC_NO_ALLOCATION_MARKER in str(exc))
