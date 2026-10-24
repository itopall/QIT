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
