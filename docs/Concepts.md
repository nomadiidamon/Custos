# VM concepts

- **VMConfig** describes a guest, its resources, disk and explicitly declared
  isolation settings. It is independent of the hypervisor.
- **Backend** is the interface for creating, starting, stopping, inspecting,
  listing and deleting VMs.
- **VMState** describes the lifecycle shared by future implementations.
- **QEMU** is the first planned backend. Its launch preparation translates a
  supported VMConfig into an argument list, without starting a process.

Custos may eventually become the shared security and permissions layer for
Domus-AI. That integration and the interpretation of agent state are not part
of this implementation.
