#include "hpd.h"
#include <assert.h>

int main(void)
{
    for (unsigned mv = 3000; mv <= 3600; ++mv) {
        /* Worst-case modeled low and high readings, rounded toward the band. */
        assert(!hpd_present((490u * 4095 + mv - 1) / mv, mv, true, true));
        assert(hpd_present(1040u * 4095 / mv, mv, true, false));
        assert(!hpd_present(800u * 4095 / mv, mv, true, false));
        assert(hpd_present(800u * 4095 / mv, mv, true, true));
    }
    assert(!hpd_present(1500, 3300, false, true));
    assert(!hpd_present(1500, 2900, true, true));
    assert(!hpd_present(4095, 3300, true, true));
}
