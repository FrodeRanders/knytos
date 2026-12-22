%% SPDX-License-Identifier: Apache-2.0
-module(knytos_service_boot).
-export([observe/3]).

%% The registered init root enters through upstream erl_init. This separate
%% observer retains startup supervision without replacing that root process.
observe(Init,Deadline,BootToken) ->
    try boot(Init,Deadline,BootToken)
    catch Class:Reason:Stack ->
        erlang:display({knytos_beam_service_failed,Class,Reason,Stack}),
        erlang:halt(abort)
    end.

boot(Init,Deadline,BootToken) ->
    process_flag(trap_exit,true),
    {Watch,WatchRef} = spawn_monitor(fun() ->
        Remaining = max(0,Deadline-erlang:monotonic_time(millisecond)),
        receive stop -> ok after Remaining ->
            erlang:display({knytos_beam_service_failed,boot_timeout}),
            erlang:halt(abort)
        end
    end),
    App = knytos_service_image:application(),
    Applications = knytos_service_image:applications(),
    BootFile = knytos_service_image:boot_file(),
    receive {init_registered,Init} -> ok end,
    InitRef = monitor(process,Init),
    Init = whereis(init),
    {initial_call,{erl_init,start,2}} = process_info(Init,initial_call),
    true = Init =/= self(),
    erlang:display({knytos_beam_init_root,Init,self()}),
    erlang:display({knytos_beam_erl_init,started}),
    %% Release init before the synchronous startup subscription: it must enter
    %% its receive loop to answer. The watchdog retains the original deadline.
    Init ! {native_boot_observer_ready,self()},
    case init:notify_when_started(self()) of
        ok -> ok = init:wait_until_started();
        started -> ok
    end,
    %% OTP's public started notification also accepts script progress=started.
    %% Wait for init's exact normal boot-worker exit, without a status poll.
    receive
        {native_init_complete,Init,BootToken,BootPid} when is_pid(BootPid) ->
            erlang:display({knytos_beam_init_complete,Init,BootPid});
        {'DOWN',InitRef,process,Init,Reason0} -> error({init_terminated,Reason0})
    after max(0,Deadline-erlang:monotonic_time(millisecond)) -> error(boot_timeout)
    end,
    {started,started} = init:get_status(),
    {"Knytos native application","1"} = init:script_id(),
    ExpectedBoot = BootFile ++ ".boot",
    ExpectedBoot = init:script_name(),
    erlang:display({knytos_beam_boot_file,ExpectedBoot,init:script_id()}),
    Running = application:which_applications(),
    Masters = lists:append([begin
        case lists:keymember(A,1,Running) of
            true -> ok;
            false -> error({application_not_running,A})
        end,
        case Kind of
            library ->
                undefined = application_controller:get_master(A),
                {ok,[]} = application:get_key(A,mod),
                [];
            {callback,Callback} ->
                Master = application_controller:get_master(A), true = is_pid(Master),
                Ref = monitor(process,Master),
                true = is_process_alive(Master),
                Path = Directory ++ "/" ++ atom_to_list(Callback) ++ ".beam",
                Path = code:which(Callback),
                [{Ref,A,Master}]
        end
    end || {A,Kind,Directory} <- Applications]),
    true = is_process_alive(whereis(kernel_sup)),
    true = is_process_alive(Init),
    case erlang:monotonic_time(millisecond) =< Deadline of
        true -> ok;
        false -> error(boot_timeout)
    end,
    Watch ! stop,
    receive {'DOWN',WatchRef,process,Watch,normal} -> ok
    after max(0,Deadline-erlang:monotonic_time(millisecond)) -> error(boot_timeout)
    end,
    case erlang:monotonic_time(millisecond) =< Deadline of
        true -> ok;
        false -> error(boot_timeout)
    end,
    erlang:display({knytos_beam_service,App,started}),
    %% Only the original init handoff with the boot reference changes how
    %% master exits are handled. OTP will terminate this observer during stop.
    receive
        {native_stop,Init,BootToken} ->
            Init = whereis(init),
            erlang:display({knytos_beam_stop,requested,Init,self()}),
            ok = init:stop(),
            receive
                {'DOWN',InitRef,process,Init,Why} -> error({init_terminated,Why})
            end;
        {'DOWN',InitRef,process,Init,Reason} -> error({init_terminated,Reason});
        {'DOWN',Ref,process,Master,Reason} ->
            {Ref,FailedApp,Master} = lists:keyfind(Ref,1,Masters),
            error({application_terminated,FailedApp,Reason})
    end.
