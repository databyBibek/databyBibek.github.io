"""Set POSIX resource limits before replacing this process with a trusted executable."""

import os
import resource
import sys


def restrict(kind, maximum):
    _, hard = resource.getrlimit(kind)
    if hard != resource.RLIM_INFINITY:
        maximum = min(maximum, hard)
    resource.setrlimit(kind, (maximum, maximum))


if __name__ == "__main__":
    memory, seconds, output = map(int, sys.argv[1:4])
    restrict(resource.RLIMIT_AS, memory)
    restrict(resource.RLIMIT_CPU, seconds)
    restrict(resource.RLIMIT_FSIZE, output)
    restrict(resource.RLIMIT_CORE, 0)
    os.umask(0o077)
    os.execv(sys.argv[4], sys.argv[4:])
