%% SPDX-License-Identifier: Apache-2.0
-module(knytos_restart_probe).
-behaviour(supervisor).
-export([run/0, init/1, log/2]).

run() ->
    process_flag(trap_exit, true),
    %% Bootstrap the real logger config/backend directly; logger_server and
    %% application boot remain separate. This process owns the ETS table.
    Tid = logger_config:new(logger),
    true = logger_config:create(Tid, primary,
        #{level => notice, metadata => #{}, filters => [],
          filter_default => log, handlers => [restart_probe]}),
    true = logger_config:create(Tid, restart_probe,
        #{id => restart_probe, module => ?MODULE, level => all, filters => [],
          filter_default => log, config => #{recipient => self()}}),
    Payload = list_to_binary(lists:duplicate(8192, 42)),
    normal_exits(32, Payload),
    erlang:display({beam_restart_phase, normal_exits_pass, 32}),
    {ok, Sup} = supervisor:start_link(?MODULE, self()),
    Server = started(),
    Last = restart(32, Sup, Server, Payload),
    erlang:display({beam_restart_phase, logger_reports_pass, 32}),
    0 = gen_server:call(Last, get, 2000),
    SupMonitor = monitor(process, Sup),
    LastMonitor = monitor(process, Last),
    ok = gen_server:stop(Sup, shutdown, 2000),
    down(Last, LastMonitor, shutdown),
    down(Sup, SupMonitor, shutdown),
    receive {'EXIT', Sup, shutdown} -> ok
    after 2000 -> error(supervisor_link_timeout)
    end,
    erlang:display({beam_restart_phase, supervisor_stop_pass}),
    erlang:display({knytos_beam_restart, 32, 32, cleanup_pass}),
    erlang:halt(abort).

init(Observer) ->
    Child = #{id => counter, start => {knytos_restart_server, start_link, [Observer]},
              restart => permanent, shutdown => 2000,
              type => worker, modules => [knytos_restart_server]},
    {ok, {#{strategy => one_for_one, intensity => 40, period => 60}, [Child]}}.

%% A real OTP logger handler receives the complete event in producer context.
%% Routing is by handler config; pid/domain metadata is preserved for checking.
log(Event, #{config := #{recipient := Recipient}}) ->
    Recipient ! {otp_log, Event},
    ok.

normal_exits(0, _Payload) -> ok;
normal_exits(N, Payload) ->
    Observer = self(),
    {Pid, Ref} = spawn_monitor(fun() ->
        put(retained_binary, Payload),
        Timer = erlang:send_after(60000, self(), unused_timer),
        Observer ! {timer_ref, self(), Timer},
        self() ! {unread_binary, Payload},
        receive {finish, N} -> ok end
    end),
    Timer = receive {timer_ref, Pid, T} -> T
            after 2000 -> error(timer_ref_timeout) end,
    Pid ! {finish, N},
    down(Pid, Ref, normal),
    false = erlang:read_timer(Timer),
    normal_exits(N - 1, Payload).

restart(0, _Sup, Server, _Payload) -> Server;
restart(N, Sup, Server, Payload) ->
    {8192, Timer} = gen_server:call(Server, {prepare, Payload}, 2000),
    Payload = gen_server:call(Server, get, 2000),
    Ref = monitor(process, Server),
    true = exit(Server, kill),
    down(Server, Ref, killed),
    false = erlang:read_timer(Timer),
    receive
        {otp_log, #{level := error,
                    msg := {report, #{label := {supervisor, child_terminated}, report := Report}},
                    meta := #{pid := Sup, domain := [otp, sasl]}}} ->
            killed = value(reason, Report),
            Server = value(pid, value(offender, Report))
    after 2000 -> error(supervisor_log_timeout)
    end,
    Next = started(),
    false = Next =:= Server,
    [{counter, Next, worker, [knytos_restart_server]}] = supervisor:which_children(Sup),
    0 = gen_server:call(Next, get, 2000),
    restart(N - 1, Sup, Next, Payload).

started() ->
    receive {restart_child_started, Pid} when is_pid(Pid) -> Pid
    after 2000 -> error(restart_child_timeout)
    end.

down(Pid, Ref, Reason) ->
    receive {'DOWN', Ref, process, Pid, Reason} -> ok
    after 2000 -> error({process_down_timeout, Reason})
    end.

value(Key, [{Key, Value} | _]) -> Value;
value(Key, [_ | Rest]) -> value(Key, Rest).
