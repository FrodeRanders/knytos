%% SPDX-License-Identifier: Apache-2.0
-module(knytos_otp_sup).
-behaviour(supervisor).
-export([start_link/0, init/1]).

start_link() -> supervisor:start_link(?MODULE, []).

init([]) ->
    erlang:display({beam_otp_phase, supervisor_init}),
    Child = #{id => counter, start => {knytos_otp_server, start_link, []},
              restart => permanent, shutdown => 5000,
              type => worker, modules => [knytos_otp_server]},
    {ok, {#{strategy => one_for_one, intensity => 1, period => 5}, [Child]}}.
