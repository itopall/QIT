"""Qiskit-free quantum defaults shared by search and execution modules.

Kept separate so importing the HTTP worker does not map qiskit/Aer into the
RLIMIT_AS-bounded address space (Issue #25).
"""
DEFAULT_QUANTUM_BACKEND = "AerSimulator (local ideal statevector)"
DEFAULT_SHOTS = 1024
DEFAULT_SEED = 20261005
DEFAULT_GAMMA = 0.2
DEFAULT_BETA = 0.4
