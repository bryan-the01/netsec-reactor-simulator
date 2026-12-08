#include "generated.hpp"

#include <iostream>

namespace {

bool ambiguous_pairs_fail_safe_for_all_sensor_orders() {
    constexpr int permutations[][3] = {
        {700, 740, 780},
        {700, 780, 740},
        {740, 700, 780},
        {740, 780, 700},
        {780, 700, 740},
        {780, 740, 700},
    };
    for (const auto& readings : permutations) {
        strucpp::Program_MAIN controller;
        controller.SENSOR_1_TEMPERATURE_X10 = readings[0];
        controller.SENSOR_2_TEMPERATURE_X10 = readings[1];
        controller.SENSOR_3_TEMPERATURE_X10 = readings[2];
        controller.run();

        if (controller.SENSOR_VOTE_VALID
            || !controller.SENSOR_1_REJECTED
            || !controller.SENSOR_2_REJECTED
            || !controller.SENSOR_3_REJECTED
            || controller.PUMP_SPEED_PERCENT != 100) {
            return false;
        }
    }
    return true;
}

bool unique_pair_rejects_only_outlier() {
    strucpp::Program_MAIN controller;
    controller.SENSOR_1_TEMPERATURE_X10 = 700;
    controller.SENSOR_2_TEMPERATURE_X10 = 720;
    controller.SENSOR_3_TEMPERATURE_X10 = 900;
    controller.run();

    return controller.SENSOR_VOTE_VALID
        && !controller.SENSOR_1_REJECTED
        && !controller.SENSOR_2_REJECTED
        && controller.SENSOR_3_REJECTED
        && controller.VOTED_TEMPERATURE_X10 == 710
        && controller.PUMP_SPEED_PERCENT == 44;
}

bool unanimous_group_averages_all_sensors() {
    strucpp::Program_MAIN controller;
    controller.SENSOR_1_TEMPERATURE_X10 = 700;
    controller.SENSOR_2_TEMPERATURE_X10 = 720;
    controller.SENSOR_3_TEMPERATURE_X10 = 740;
    controller.run();

    return controller.SENSOR_VOTE_VALID
        && !controller.SENSOR_1_REJECTED
        && !controller.SENSOR_2_REJECTED
        && !controller.SENSOR_3_REJECTED
        && controller.VOTED_TEMPERATURE_X10 == 720
        && controller.PUMP_SPEED_PERCENT == 48;
}

}  // namespace

int main() {
    if (!ambiguous_pairs_fail_safe_for_all_sensor_orders()) {
        std::cerr << "ambiguous agreement pairs did not trigger fail-safe cooling\n";
        return 1;
    }
    if (!unique_pair_rejects_only_outlier()) {
        std::cerr << "unique agreement pair did not reject only the outlier\n";
        return 1;
    }
    if (!unanimous_group_averages_all_sensors()) {
        std::cerr << "unanimous sensor group did not average all readings\n";
        return 1;
    }
    std::cout << "OPENPLC_VOTING_TESTS_OK\n";
    return 0;
}
