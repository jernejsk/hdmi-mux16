#ifndef HDMI_MUX16_HPD_H
#define HDMI_MUX16_HPD_H

#include <stdbool.h>
#include <stdint.h>

enum { HPD_A_ADC_CHANNEL = 11, HPD_B_ADC_CHANNEL = 15 };

/* Use a settled 12-bit conversion and measured VDDA. Pass false for
 * was_high at route selection and after any invalid or stale reading.
 * Sample with the demux isolated or the HPD kill switch released. */
static inline bool hpd_present(uint16_t code, uint16_t vdda_mv,
                               bool valid, bool was_high)
{
    if (!valid || vdda_mv < 3000 || vdda_mv > 3600 || code >= 4095)
        return false;
    uint32_t scaled = (uint32_t)code * vdda_mv;
    return was_high ? scaled >= 650u * 4095u : scaled > 900u * 4095u;
}

#endif
