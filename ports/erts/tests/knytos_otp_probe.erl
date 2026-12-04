%% SPDX-License-Identifier: Apache-2.0
-module(knytos_otp_probe).
-export([run/0]).

run() ->
    erlang:display({beam_otp_phase, start}),
    {ok, Sup} = knytos_otp_sup:start_link(),
    [{counter, Server, worker, [knytos_otp_server]}] = supervisor:which_children(Sup),
    true = is_pid(Server),
    erlang:display({beam_otp_phase, supervisor_started}),
    500500 = calls(Server, 1000),
    ok = gen_server:cast(Server, {add, 10}),
    500510 = gen_server:call(Server, get, 2000),
    erlang:display({beam_otp_phase, calls_pass}),
    500510 = sys:get_state(Server, 2000),
    ok = sys:suspend(Server, 2000),
    500510 = sys:get_state(Server, 2000),
    ok = sys:resume(Server, 2000),
    500510 = gen_server:call(Server, get, 2000),
    erlang:display({beam_otp_phase, system_messages_pass}),
    {ok, #{id := counter, restart := permanent, type := worker}} =
        supervisor:get_childspec(Sup, counter),
    Counts = supervisor:count_children(Sup),
    1 = value(active, Counts),
    1 = value(specs, Counts),
    1 = value(workers, Counts),
    0 = value(supervisors, Counts),
    Ref = make_ref(),
    erlang:send_after(25, Server, {timer, self(), Ref}),
    receive {timer_reply, Ref, 500510} -> ok
    after 2000 -> error(otp_service_timer_timeout)
    end,
    erlang:display({knytos_beam_otp, 1000, 500510, supervision_pass}),
    %% Supervisor and service stay alive. Ordinary OTP shutdown and child
    %% retirement remain separate from this retained-VM execution experiment.
    erlang:halt(abort).

calls(Server, 0) -> gen_server:call(Server, get, 2000);
calls(Server, N) ->
    _ = gen_server:call(Server, {add, N}, 2000),
    calls(Server, N - 1).

value(Key, [{Key, Value} | _]) -> Value;
value(Key, [_ | Rest]) -> value(Key, Rest).
