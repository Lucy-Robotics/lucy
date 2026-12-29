using System.Net.NetworkInformation;

namespace Lucy.Core;

public static class LocalPorts
{
    private const int PortsTried = 50;

    public static int FirstFree(int first, Func<int, bool>? inUse = null) =>
        Enumerable.Range(first, PortsTried + 1).FirstOrDefault(port => !(inUse ?? IsInUse)(port), first);

    private static bool IsInUse(int port) =>
        IPGlobalProperties.GetIPGlobalProperties().GetActiveTcpListeners().Any(listener => listener.Port == port);
}
