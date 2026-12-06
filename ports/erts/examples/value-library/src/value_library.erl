%% SPDX-License-Identifier: Apache-2.0
-module(value_library).
-export([sum/1]).

sum(Values) ->
    {ok,Scale} = application:get_env(value_library,scale),
    Scale * lists:sum(Values).
